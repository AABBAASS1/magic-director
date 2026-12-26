"""Changing the finished video by typing (spec F19).

The run stays FINAL_READY throughout, so the video the user has is never at risk:

- a look change grades the clips with ffmpeg on this computer and costs nothing;
- a remake is a proposal with a price. Only the user's press buys it, through the SpendGate;
- either way the result is a new version (Cut), and the older ones stay.

FinalEditor is RunService's other half: it works through the same session, gate and helpers.
"""

import hashlib
import logging
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path

from sqlmodel import col, select, update

from app.assembly.assemble import assemble
from app.assembly.look import Look, apply_look
from app.checks.picture_check import PictureChecker
from app.job_kind import JobKind
from app.llm.explain import explain_llm_failure
from app.llm.validated import LlmFailed
from app.planning.schema import Brief, EditableShot, EditPlan
from app.providers.base import JobSpec
from app.runs.cuts import (
    CutClip,
    EditStep,
    clips_json,
    current_clips,
    cuts_of,
    rendering_edit,
    steps_json,
    steps_of,
)
from app.runs.cuts import new_cap as cap_needed
from app.runs.models import Cut, FinalEdit, Job, JobState, Run, RunStatus, ShotRow, utc_now
from app.runs.service import (
    FEEDBACK_MAX_CHARS,
    InvalidSettings,
    InvalidState,
    PlannerUnavailable,
    RunNotFound,
    RunService,
    Transition,
)
from app.runs.tally import tally
from app.spend.gate import HOLDING_STATES, BudgetExceeded, BudgetFrozen

__all__ = ["FinalEditor", "current_clips"]

logger = logging.getLogger(__name__)

PROMPT_MAX_CHARS = 1000
BUSY = "A change is still being made. Wait for it to finish."
FREE = " (no credits spent on it)"
LAST_SHOT = "A video needs at least one shot, so the last one can't be deleted."
REMOVED = "This version of the video no longer has that shot."
UNKNOWN = "Magic Hour never confirmed it, so its credits stay held"


@dataclass(frozen=True)
class Bought:
    """How one step ended: the new clip, or why there is none."""

    clip: CutClip | None
    why: str = ""
    # The cap is reached: the steps after this one can't be bought either.
    stop: bool = False


def _over_the_cap(numbers: list[int]) -> str:
    if len(numbers) == 1:
        return f"Shot {numbers[0]} kept its old clip: it doesn't fit under your cap."
    listed = ", ".join(str(number) for number in numbers[:-1]) + f" and {numbers[-1]}"
    return f"Shots {listed} kept their old clips: they don't fit under your cap."


class FinalEditor:
    def __init__(self, service: RunService, picture_checker: PictureChecker | None = None) -> None:
        self.service = service
        # Looks at a redrawn opening picture before its clip is bought; None skips that.
        self.picture_checker = picture_checker
        self.session = service.session

    # ---- asking ------------------------------------------------------------------

    def request(
        self, run_id: str, text: str, shot_id: str | None, on_screen: str | None = None
    ) -> Run:
        """Sort the user's words; make a free change at once, or propose a remake.

        Without a `shot_id` the words decide which shots change; `on_screen` is the shot the
        player is on, in case they don't say.

        Nothing is bought here. Raises InvalidState unless the video is finished and no
        other change is being made.
        """
        words = text.strip()
        if not 1 <= len(words) <= FEEDBACK_MAX_CHARS:
            raise InvalidSettings(f"A change must be 1 to {FEEDBACK_MAX_CHARS} characters.")
        run = self._finished(run_id)
        if run.brief_json is None:
            raise InvalidState("This run was made by an older version and can't be changed here.")
        brief = Brief.model_validate_json(run.brief_json)
        shots = self.service._shots(run.id)
        clips = {clip.shot_id: clip for clip in self._clips(run)}
        shots = [shot for shot in shots if shot.id in clips]
        chosen = [self.service._get_shot(run, shot_id)] if shot_id else shots
        if shot_id and shot_id not in clips:
            raise InvalidState(f"{REMOVED} Go back to a version that has it.")
        watching = next((shot.index + 1 for shot in chosen if shot.id == on_screen), None)
        editable = [
            EditableShot(number=shot.index + 1, description=shot.description,
                         prompt=clips[shot.id].prompt, look=clips[shot.id].look,
                         video=Path(clips[shot.id].path))
            for shot in chosen
        ]
        base = run.current_cut_id
        self.session.commit()  # nothing may be pending while the planner runs
        try:
            plan = self.service.planner.edit_video(brief, editable, words, on_screen=watching,
                                                   run_id=run.id)
            plan.validate_against([shot.number for shot in editable])  # untrusted, like any plan
        except (LlmFailed, ValueError) as error:
            logger.warning("Edit failed for run %s: %s", run.id, error, exc_info=True)
            raise PlannerUnavailable(
                f"The planner could not read that change. {explain_llm_failure(error)} "
                "Nothing was changed."
            ) from error

        edit = FinalEdit(run_id=run.id, request=words, shot_id=shot_id, status="done",
                         base_cut_id=base)
        by_number = {shot.index + 1: shot for shot in shots}
        if plan.kind == "unsupported":
            edit.status, edit.message = "refused", plan.reason.strip()
        elif plan.kind == "remove":
            gone = {by_number[number].id for number in plan.shots}
            if len(gone) == len(clips):
                edit.status, edit.message = "refused", LAST_SHOT
            else:
                self._publish(run, {}, words, without=gone)
        elif plan.look is not None and plan.kind == "look":
            changed = {}
            for number in plan.shots:
                clip = clips[by_number[number].id]
                changed[clip.shot_id] = clip.model_copy(
                    update={"look": clip.look.plus(plan.look)})
            try:
                self._publish(run, changed, words)
            except RuntimeError as error:  # ffmpeg
                logger.warning("Look change failed for run %s: %s", run.id, error)
                raise InvalidState("The new look could not be made. Nothing was changed.") from error
        else:
            steps = self._steps(run, plan, by_number)
            edit.status, edit.steps_json = "proposed", steps_json(steps)
            edit.quote = sum(step.price for step in steps)
            edit.balance = self.service.gate.balance()
            edit.message = (plan.problem or "").strip() or None
        self._drop_proposals(run.id)
        self.session.add(edit)
        self.session.commit()
        self.session.refresh(run)
        return run

    def remove_shot(self, run_id: str, shot_id: str) -> Run:
        """Take a shot out and join the rest. Free, and the version with it stays."""
        run = self._finished(run_id)
        shot = self.service._get_shot(run, shot_id)
        clips = self._clips(run)
        if shot.id not in {clip.shot_id for clip in clips}:
            raise InvalidState(REMOVED)
        if len(clips) == 1:
            raise InvalidState(LAST_SHOT)
        note, base = f"Deleted shot {shot.index + 1}", run.current_cut_id
        self._publish(run, {}, note, without={shot.id})
        self._drop_proposals(run.id)
        # Newest change: an older one's message no longer describes the video on screen.
        self.session.add(FinalEdit(run_id=run.id, request=note, shot_id=shot.id, status="done",
                                   base_cut_id=base))
        self.session.commit()
        self.session.refresh(run)
        return run

    def _steps(self, run: Run, plan: EditPlan, by_number: dict[int, ShotRow]) -> list[EditStep]:
        picture_price = self.service.catalog.cheapest_edit()[2]
        steps = []
        for change in sorted(plan.edits, key=lambda change: change.number):
            shot = by_number[change.number]
            picture = (change.picture or "").strip() or None
            price = self.service.catalog.cost(shot.model, run.final_resolution, shot.seconds)
            steps.append(EditStep(shot_id=shot.id, number=change.number, prompt=change.prompt,
                                  picture=picture, price=price + (picture_price if picture else 0)))
        return steps

    # ---- deciding ----------------------------------------------------------------

    def confirm(
        self, run_id: str, edit_id: str, quote: int, new_cap: int | None,
        prompts: dict[str, str],
    ) -> Transition:
        """The user pressed the price. True only for the press that started it.

        `new_cap` is the cap the button named, or None if it named none. `prompts` are
        the user's own versions of the suggested ones, by shot id.
        """
        run = self.service._get_run(run_id)
        self.session.refresh(run)
        edit = self._edit(run, edit_id)
        if edit.status in ("rendering", "done", "failed"):
            return Transition(run, False)  # a repeat press
        self._finished(run_id)
        if edit.status != "proposed":
            raise InvalidState(f"This change is {edit.status}; type it again.")
        if edit.base_cut_id != run.current_cut_id:
            raise InvalidState("The video changed since this was suggested; type it again.")
        if quote != edit.quote:
            raise InvalidState(f"The price is {edit.quote:,} credits, not {quote:,}.")
        ledger = self.service.gate.ledger_for(self.session, run)
        if ledger.overrun > 0:
            raise InvalidState("Spending is frozen because the provider charged more than it quoted.")
        needed = cap_needed(ledger, edit)
        if needed != new_cap:
            raise InvalidState(
                f"This needs a cap of {needed:,} credits. Check it and press again."
                if needed is not None
                else "The cap no longer has to go up. Check it and press again."
            )
        self.check_balance(run_id, edit_id)
        self.service.require_credits(edit.quote)
        started = (
            update(FinalEdit)
            .where(col(FinalEdit.id) == edit.id)
            .where(col(FinalEdit.status) == "proposed")
            .values(status="rendering", started_at=utc_now(),
                    steps_json=steps_json(self._with_prompts(steps_of(edit), prompts)))
        )
        if self.service._execute(started) != 1:
            self.session.rollback()
            return Transition(run, False)
        self.session.commit()
        if needed is not None:
            try:
                self.service._raise_cap(run, needed, (RunStatus.FINAL_READY,),
                                        "Raised for a change to the final video, confirmed")
            except (InvalidState, InvalidSettings):
                self.session.refresh(edit)
                edit.status, edit.started_at = "proposed", None  # nothing was bought
                self.session.commit()
                raise
        self.session.refresh(run)
        return Transition(run, True)

    @staticmethod
    def _with_prompts(steps: list[EditStep], prompts: dict[str, str]) -> list[EditStep]:
        if not set(prompts) <= {step.shot_id for step in steps}:
            raise InvalidState("One of these prompts is for a shot this change doesn't touch.")
        mine = {shot_id: text.strip() for shot_id, text in prompts.items()}
        if any(not 1 <= len(text) <= PROMPT_MAX_CHARS for text in mine.values()):
            raise InvalidSettings(f"A prompt must be 1 to {PROMPT_MAX_CHARS} characters.")
        return [step.model_copy(update={"prompt": mine.get(step.shot_id, step.prompt)})
                for step in steps]

    def check_balance(self, run_id: str, edit_id: str) -> Run:
        """Ask again how many credits the account has, e.g. after the user bought some. Free."""
        run = self.service._get_run(run_id)
        edit = self._edit(run, edit_id)
        if edit.status == "proposed":
            edit.balance = self.service.gate.balance()
            self.session.commit()
        self.session.refresh(run)
        return run

    def cancel(self, run_id: str, edit_id: str) -> Run:
        run = self.service._get_run(run_id)
        edit = self._edit(run, edit_id)
        if edit.status == "rendering":
            raise InvalidState(BUSY)
        if edit.status == "proposed":
            self._drop_proposals(run.id)
            self.session.commit()
        self.session.refresh(run)
        return run

    def use_cut(self, run_id: str, cut_id: str) -> Run:
        """Show another version. Free: every version keeps its own file."""
        run = self._finished(run_id)
        cut = self.session.get(Cut, cut_id)
        if cut is None or cut.run_id != run.id:
            raise RunNotFound(f"No version with id {cut_id} in run {run.id}")
        run.current_cut_id, run.video_path = cut.id, cut.video_path
        self._drop_proposals(run.id)
        self.session.commit()
        self.session.refresh(run)
        return run

    # ---- making it ---------------------------------------------------------------

    def render(self, run_id: str) -> None:
        """Buy what a confirmed remake still owes, then join the new version.

        Safe to run again after a restart: each step first looks at what was already bought.
        A shot that fails keeps its old clip, and the ones that worked are still used.
        """
        edit = rendering_edit(self.session, run_id)
        if edit is None:
            return
        run = self.service._get_run(run_id)
        shots = {shot.id: shot for shot in self.service._shots(run_id)}
        fresh: dict[str, CutClip] = {}
        problems: list[str] = []
        steps = steps_of(edit)
        for position, step in enumerate(steps):
            result = self._buy(run, edit, shots[step.shot_id], step)
            if result.clip is not None:
                fresh[step.shot_id] = result.clip
            elif result.stop:
                problems.append(_over_the_cap([later.number for later in steps[position:]]))
                break
            else:
                problems.append(f"Shot {step.number} kept its old clip: {result.why}.")
        if fresh:
            self._publish(run, fresh, edit.request)
            run.tally_json = tally(self.session, run, self.service.gate).model_dump_json()
        edit.status = "done" if fresh else "failed"
        edit.message = " ".join(problems) or None
        self.session.commit()

    def fail(self, run_id: str, message: str) -> None:
        """After an unexpected error: say so. The finished video is untouched."""
        edit = rendering_edit(self.session, run_id)
        if edit is not None:
            edit.status, edit.message = "failed", message
            self.session.commit()

    def steps(self, edit: FinalEdit) -> list[EditStep]:
        return steps_of(edit)

    def _buy(self, run: Run, edit: FinalEdit, shot: ShotRow, step: EditStep) -> Bought:
        """One shot: its changed picture if it needs one, then its clip."""
        old = next(clip for clip in self._clips(run) if clip.shot_id == shot.id)
        picture, paid = old.picture, 0
        if step.picture is not None:
            model, size, _ = self.service.catalog.cheapest_edit()
            job, why, stop = self._job(run, edit, JobSpec(
                shot_id=shot.id, kind=JobKind.STILL, model=model, resolution=size, seconds=0,
                prompt=f"{step.picture.rstrip(' .')}. Keep everything else in the image the same.",
                image_path=picture))
            if job is None:
                return Bought(None, why, stop)
            before, picture, paid = picture, job.video_path, job.charged or 0
            wrong = self._still_wrong(run, before, picture, step.picture)
            if wrong is not None:
                return Bought(None, f"its new opening picture still looked wrong ({wrong}), so "
                                    f"the clip was not bought. The picture cost {paid} credits")
        job, why, stop = self._job(run, edit, JobSpec(
            shot_id=shot.id, kind=JobKind.REMAKE, model=shot.model,
            resolution=run.final_resolution, seconds=shot.seconds, prompt=step.prompt,
            image_path=picture))
        if job is None or job.video_path is None:
            if paid:
                why = (f"{why.replace(FREE, '')}. Its new opening picture was already made, "
                       f"for {paid} credits")
            return Bought(None, why, stop)
        return Bought(old.model_copy(update={
            "job_id": job.id, "prompt": step.prompt, "picture": picture}))

    def _still_wrong(
        self, run: Run, before: str | None, after: str | None, wanted: str
    ) -> str | None:
        if self.picture_checker is None or after is None:
            return None
        self.session.commit()  # nothing may be pending while the model looks
        return self.picture_checker.still_wrong(
            Path(before) if before else None, Path(after), wanted, run.id)

    def _job(self, run: Run, edit: FinalEdit, spec: JobSpec) -> tuple[Job | None, str, bool]:
        """This edit's job for a shot, bought at most once. (job, why not, cap reached)"""
        job = self._existing(run, edit, spec)
        if job is None or job.state == JobState.FAILED:  # a failed one was free: try again
            try:
                attempt = self.service._submit_and_wait(run, spec)
            except (BudgetExceeded, BudgetFrozen):
                return None, "", True
            if attempt.succeeded:
                return attempt.job, "", False
            job = self._existing(run, edit, spec)  # also there when the submit was refused
        if job is not None and job.state == JobState.SUCCEEDED:
            return job, "", False
        if job is None or job.state in HOLDING_STATES:
            return None, UNKNOWN, False
        reason = (job.error or "it failed").strip().rstrip(".")[:160]
        return None, f"{reason}{FREE}", False

    def _existing(self, run: Run, edit: FinalEdit, spec: JobSpec) -> Job | None:
        assert edit.started_at is not None
        return self.session.exec(
            select(Job)
            .where(Job.run_id == run.id, Job.shot_id == spec.shot_id, Job.kind == spec.kind,
                   col(Job.created_at) >= edit.started_at)
            .order_by(col(Job.created_at).desc())
        ).first()

    # ---- versions ----------------------------------------------------------------

    def _clips(self, run: Run) -> list[CutClip]:
        """The clips on screen; for a video never changed before, as it first finished."""
        clips = current_clips(self.session, run)
        if clips:
            return clips
        for shot in self.service._shots(run.id):
            job = self.session.get(Job, shot.final_job_id) if shot.final_job_id else None
            if job is None or job.video_path is None:
                raise InvalidState(f"Shot {shot.index + 1} has no finished clip to change.")
            clips.append(CutClip(
                shot_id=shot.id, job_id=job.id, prompt=shot.prompt, look=Look(),
                picture=self.service._still_path(shot) or run.anchor_path, path=job.video_path))
        return clips

    def _publish(
        self, run: Run, changed: dict[str, CutClip], note: str,
        without: Collection[str] = (),
    ) -> None:
        """Join a new version from the one on screen, with `changed` swapped in and the shots
        in `without` left out, and show it.

        The slow part (ffmpeg) runs with no transaction open. The new version only takes over
        if the one it was built from is still on screen.
        """
        old = self._clips(run)
        base, first_video = run.current_cut_id, run.video_path
        self.session.commit()
        clips = [self._graded(run, changed.get(clip.shot_id, clip)) for clip in old
                 if clip.shot_id not in without]
        cut = Cut(run_id=run.id, number=0, note=note, video_path="", clips_json=clips_json(clips))
        dest = self.service.settings.media_dir / run.id / f"final-{cut.id}.mp4"
        assemble([Path(clip.path) for clip in clips], dest, run.final_resolution)
        cut.video_path = str(dest)

        shown = (
            update(Run)
            .where(col(Run.id) == run.id)
            .where(col(Run.status) == RunStatus.FINAL_READY)
            .where(col(Run.current_cut_id) == base if base else col(Run.current_cut_id).is_(None))
            .values(current_cut_id=cut.id, video_path=str(dest))
        )
        if self.service._execute(shown) != 1:
            self.session.rollback()
            dest.unlink(missing_ok=True)
            raise InvalidState("The video changed meanwhile, so this change was dropped. Try again.")
        numbers = [other.number for other in cuts_of(self.session, run.id)]
        if not numbers:
            assert first_video is not None
            self.session.add(Cut(run_id=run.id, number=1, note="Original", video_path=first_video,
                                 clips_json=clips_json(old)))
            numbers = [1]
        cut.number = max(numbers) + 1
        self.session.add(cut)
        self.session.commit()
        self.session.refresh(run)

    def _graded(self, run: Run, clip: CutClip) -> CutClip:
        """The clip with a file that shows its look. The same look on the same render is
        the same file, so it is made once."""
        job = self.session.get(Job, clip.job_id)
        if job is None or job.video_path is None:
            raise InvalidState("A clip of this video is missing.")
        source = Path(job.video_path)
        if clip.look.is_neutral:
            return clip.model_copy(update={"path": str(source)})
        name = hashlib.sha256(clip.look.model_dump_json().encode()).hexdigest()[:10]
        dest = source.with_name(f"{source.stem}-{name}.mp4")
        if not dest.is_file():
            apply_look(source, dest, clip.look)
        return clip.model_copy(update={"path": str(dest)})

    # ---- helpers -----------------------------------------------------------------

    def _finished(self, run_id: str) -> Run:
        run = self.service._get_run(run_id)
        self.session.refresh(run)
        self.service._require(run, (RunStatus.FINAL_READY,), "change the final video")
        if rendering_edit(self.session, run.id) is not None:
            raise InvalidState(BUSY)
        return run

    def _edit(self, run: Run, edit_id: str) -> FinalEdit:
        edit = self.session.get(FinalEdit, edit_id)
        if edit is None or edit.run_id != run.id:
            raise RunNotFound(f"No change with id {edit_id} in run {run.id}")
        self.session.refresh(edit)
        return edit

    def _drop_proposals(self, run_id: str) -> None:
        self.service._execute(
            update(FinalEdit)
            .where(col(FinalEdit.run_id) == run_id)
            .where(col(FinalEdit.status) == "proposed")
            .values(status="cancelled")
        )

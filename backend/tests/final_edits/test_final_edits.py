"""Typing a change on the Final screen (spec F19): free looks, priced remakes, versions."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.config import Settings
from app.media import clip_seconds
from app.planning.fake import FakePlanner
from app.planning.schema import Brief, EditableShot, EditPlan, ShotEdit
from app.providers.base import JobSpec, ProviderRejected
from app.providers.fake import FakeVideoProvider
from app.runs.final_edits import FinalEditor, current_clips
from app.runs.models import (
    BudgetChange,
    FinalEdit,
    Job,
    JobKind,
    JobState,
    Run,
    RunStatus,
    ShotRow,
    ShotStatus,
)
from app.runs.service import InvalidState, PendingRender, RunNotFound, RunService
from app.runs.tally import tally
from app.spend.gate import SpendGate
from tests.api.helpers import finish_run, wait_until
from tests.runs.helpers import approve_and_accept

DARKER = "add a bit of darkness"
SPIN = "the can spins slowly"


class PicturePlanner(FakePlanner):
    """Answers like the real planner does for "make the can red": the picture changes too."""

    def edit_video(self, brief: Brief, shots: list[EditableShot], request: str, *,
                   on_screen: int | None = None, run_id: str | None = None) -> EditPlan:
        return EditPlan(kind="remake", shots=[s.number for s in shots], look=None, reason="Red can.",
                        edits=[ShotEdit(number=s.number, prompt=f"{s.prompt}, red can",
                                        picture="make the can red") for s in shots])


@pytest.fixture
def service(session: Session, catalog: Catalog, gate: SpendGate, settings: Settings) -> RunService:
    # 480p, so ffmpeg has little to do: every edit joins the whole video again.
    small = settings.model_copy(update={"default_final_resolution": "480p"})
    return RunService(session, FakePlanner(), catalog, gate, small)


@pytest.fixture
def editor(service: RunService) -> FinalEditor:
    return FinalEditor(service)


@pytest.fixture
def run(service: RunService) -> Run:
    run = service.create_run("A 15-second ad for a cold brew can", None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    for shot in shots_of(service, run):
        service.approve_shot(run.id, shot.id)
    service.finalize(run.id)
    service.render_finals(run.id)
    service.session.refresh(run)
    assert run.status == RunStatus.FINAL_READY
    return run


def shots_of(service: RunService, run: Run) -> list[ShotRow]:
    rows = service.session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all()
    return sorted(rows, key=lambda shot: shot.index)


def edit_of(service: RunService, run: Run) -> FinalEdit:
    edit = service.run_view(run).edit
    assert edit is not None
    return edit


def spent(service: RunService, run: Run) -> int:
    return service.gate.ledger_for(service.session, run).spent


def confirm(editor: FinalEditor, run: Run, **changes: object) -> bool:
    view = editor.service.run_view(run)
    assert view.edit is not None
    values: dict[str, object] = {"quote": view.edit.quote, "new_cap": view.edit_new_cap, "prompts": {}}
    return editor.confirm(run.id, view.edit.id, **{**values, **changes}).changed  # type: ignore[arg-type]


def remakes(provider: FakeVideoProvider) -> list[str]:
    return [spec.shot_id for spec in provider.submitted_specs if spec.kind == JobKind.REMAKE]


# ---- a look: free, for one shot or all -------------------------------------------------


def test_a_look_change_costs_nothing_and_keeps_the_first_version(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    before, jobs, first = spent(service, run), len(provider.submitted_specs), run.video_path

    editor.request(run.id, DARKER, None)

    service.session.refresh(run)
    assert (spent(service, run), len(provider.submitted_specs)) == (before, jobs)
    assert run.status == RunStatus.FINAL_READY
    assert run.video_path != first and Path(run.video_path or "").is_file()
    assert first is not None and Path(first).is_file()
    view = service.run_view(run)
    assert [(cut.number, cut.note) for cut in view.cuts] == [(1, "Original"), (2, DARKER)]
    assert run.current_cut_id == view.cuts[1].id
    assert all(clip.look.brightness < 0 for clip in current_clips(service.session, run))


def test_one_chosen_shot_is_the_only_one_that_changes(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    second = shots_of(service, run)[1]
    editor.request(run.id, DARKER, second.id)
    service.session.refresh(run)
    assert [clip.shot_id for clip in current_clips(service.session, run)
            if not clip.look.is_neutral] == [second.id]


def test_looks_add_up_from_the_untouched_clip(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    originals = [shot.final_job_id for shot in shots_of(service, run)]
    editor.request(run.id, DARKER, None)
    editor.request(run.id, "warmer", None)
    service.session.refresh(run)
    clips = current_clips(service.session, run)
    assert all(clip.look.brightness < 0 and clip.look.warmth > 0 for clip in clips)
    assert [clip.job_id for clip in clips] == originals


def test_going_back_to_a_version_is_free_and_editing_goes_on_from_it(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    first = run.video_path
    editor.request(run.id, DARKER, None)
    service.session.refresh(run)
    original = service.run_view(run).cuts[0]

    editor.use_cut(run.id, original.id)
    service.session.refresh(run)
    assert (run.current_cut_id, run.video_path) == (original.id, first)

    editor.request(run.id, "warmer", None)
    service.session.refresh(run)
    assert current_clips(service.session, run)[0].look.brightness == 0
    assert [cut.number for cut in service.run_view(run).cuts] == [1, 2, 3]
    with pytest.raises(RunNotFound):
        editor.use_cut(run.id, "nope")


def test_something_it_cannot_do_is_said_and_changes_nothing(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    editor.request(run.id, "add music", None)
    edit = edit_of(service, run)
    assert edit.status == "refused" and edit.message
    assert service.run_view(run).cuts == ()


def test_only_a_finished_video_can_be_edited(service: RunService, editor: FinalEditor) -> None:
    fresh = service.create_run("A 15-second ad for a cold brew can", None)
    with pytest.raises(InvalidState):
        editor.request(fresh.id, DARKER, None)


# ---- a remake: priced, confirmed, capped -----------------------------------------------


def test_a_remake_is_only_a_proposal_until_its_price_is_pressed(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    shot = shots_of(service, run)[0]
    before = spent(service, run)

    editor.request(run.id, SPIN, shot.id)
    edit = edit_of(service, run)
    assert (edit.status, edit.quote) == ("proposed", 96)
    editor.render(run.id)  # nothing confirmed, so nothing to do
    assert remakes(provider) == []

    with pytest.raises(InvalidState):
        confirm(editor, run, quote=1)
    assert confirm(editor, run)
    editor.render(run.id)

    service.session.refresh(run)
    assert remakes(provider) == [shot.id]
    assert SPIN in provider.submitted_specs[-1].prompt
    assert spent(service, run) == before + 96
    assert edit_of(service, run).status == "done"
    assert [cut.note for cut in service.run_view(run).cuts] == ["Original", SPIN]


def test_the_users_own_words_replace_the_suggested_prompt(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    shot = shots_of(service, run)[0]
    editor.request(run.id, SPIN, shot.id)
    with pytest.raises(InvalidState):
        confirm(editor, run, prompts={shots_of(service, run)[1].id: "another shot"})
    confirm(editor, run, prompts={shot.id: "my own prompt"})
    editor.render(run.id)
    assert provider.submitted_specs[-1].prompt == "my own prompt"


def test_a_double_press_buys_once(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    editor.request(run.id, SPIN, shots_of(service, run)[0].id)
    edit = edit_of(service, run)
    assert editor.confirm(run.id, edit.id, edit.quote, None, {}).changed
    assert not editor.confirm(run.id, edit.id, edit.quote, None, {}).changed
    editor.render(run.id)
    editor.render(run.id)
    assert len(remakes(provider)) == 1


def test_a_remake_keeps_the_look_the_shot_had(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    editor.request(run.id, DARKER, None)
    editor.request(run.id, SPIN, shots_of(service, run)[0].id)
    confirm(editor, run)
    editor.render(run.id)
    service.session.refresh(run)
    assert all(clip.look.brightness < 0 for clip in current_clips(service.session, run))


def test_a_changed_picture_is_bought_first_and_priced_in(
    service: RunService, run: Run, provider: FakeVideoProvider
) -> None:
    service.planner = PicturePlanner()
    editor = FinalEditor(service)
    editor.request(run.id, "make the can red", shots_of(service, run)[0].id)
    assert edit_of(service, run).quote == 96 + 5
    count = len(provider.submitted_specs)
    confirm(editor, run)
    editor.render(run.id)
    still, clip = provider.submitted_specs[count:]
    assert (still.kind, clip.kind) == (JobKind.STILL, JobKind.REMAKE)
    assert "make the can red" in still.prompt
    job = service.session.exec(select(Job).where(Job.kind == JobKind.STILL)).one()
    assert clip.image_path == job.video_path


def leave(service: RunService, run: Run, credits: int) -> None:
    """Set the cap so that exactly `credits` are left under it."""
    run.budget = spent(service, run) + credits
    service.session.commit()


def test_a_remake_over_the_cap_needs_the_new_cap_agreed(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    leave(service, run, 47)
    editor.request(run.id, SPIN, shots_of(service, run)[0].id)
    needed = run.budget - 47 + 96
    assert service.run_view(run).edit_new_cap == needed

    for wrong in (None, needed - 1, needed + 1):
        with pytest.raises(InvalidState):
            confirm(editor, run, new_cap=wrong)
    assert edit_of(service, run).status == "proposed" and remakes(provider) == []

    confirm(editor, run)
    editor.render(run.id)
    service.session.refresh(run)
    assert run.budget == needed == spent(service, run)
    changes = service.session.exec(select(BudgetChange)).all()
    assert [(c.old_budget, c.new_budget) for c in changes] == [(needed - 49, needed)]


def test_the_gate_still_stops_a_remake_the_cap_does_not_cover(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    """Even if the price moved after the press: what fits is bought, the rest is not."""
    editor.request(run.id, SPIN, None)
    confirm(editor, run)
    leave(service, run, 96)
    editor.render(run.id)
    service.session.refresh(run)
    assert spent(service, run) <= run.budget
    assert len(remakes(provider)) == 1
    edit = edit_of(service, run)
    assert edit.status == "done"
    assert edit.message == "Shots 2 and 3 kept their old clips: they don't fit under your cap."


def test_a_failed_shot_keeps_its_clip_and_costs_nothing(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    before, video = spent(service, run), run.video_path
    editor.request(run.id, SPIN, shots_of(service, run)[0].id)
    confirm(editor, run)
    provider.fail_next = 1
    editor.render(run.id)
    service.session.refresh(run)
    edit = edit_of(service, run)
    assert edit.status == "failed" and "Shot 1" in (edit.message or "")
    assert (spent(service, run), run.video_path, run.status) == (before, video, RunStatus.FINAL_READY)


def test_a_refused_remake_says_why(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(_: object) -> str:
        raise ProviderRejected("Not enough credits in your account")

    editor.request(run.id, SPIN, shots_of(service, run)[0].id)
    confirm(editor, run)
    monkeypatch.setattr(provider, "submit", refuse)
    editor.render(run.id)
    assert "Not enough credits" in (edit_of(service, run).message or "")


def test_a_remake_the_account_cannot_pay_buys_nothing(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Not even its 5-credit picture, and the cap stays where it was."""
    service.planner = PicturePlanner()
    leave(service, run, 0)
    cap, count = run.budget, len(provider.submitted_specs)
    credits = {"left": 32}
    monkeypatch.setattr(provider, "balance", lambda: credits["left"])
    editor = FinalEditor(service)
    editor.request(run.id, "make the can red", shots_of(service, run)[0].id)
    assert edit_of(service, run).balance == 32

    with pytest.raises(InvalidState, match="You have 32 Magic Hour credits and this needs 101"):
        confirm(editor, run)
    editor.render(run.id)
    service.session.refresh(run)
    assert (run.budget, len(provider.submitted_specs)) == (cap, count)
    assert edit_of(service, run).status == "proposed"

    credits["left"] = 101  # topped up: the same proposal works
    editor.check_balance(run.id, edit_of(service, run).id)
    assert edit_of(service, run).balance == 101
    assert confirm(editor, run)


def test_a_refused_clip_says_what_its_picture_cost(
    service: RunService, run: Run, provider: FakeVideoProvider, monkeypatch: pytest.MonkeyPatch,
) -> None:
    service.planner = PicturePlanner()
    editor = FinalEditor(service)
    before, submit = spent(service, run), provider.submit

    def refuse_clips(spec: JobSpec) -> str:
        if spec.kind == JobKind.REMAKE:
            raise ProviderRejected("Not enough credits")
        return submit(spec)

    monkeypatch.setattr(provider, "submit", refuse_clips)
    editor.request(run.id, "make the can red", shots_of(service, run)[0].id)
    confirm(editor, run)
    editor.render(run.id)
    message = edit_of(service, run).message or ""
    assert spent(service, run) == before + 5
    assert "for 5 credits" in message and "no credits spent" not in message


def test_nothing_else_changes_while_a_remake_runs(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    editor.request(run.id, DARKER, None)
    editor.request(run.id, SPIN, shots_of(service, run)[0].id)
    confirm(editor, run)
    progress = service.run_view(run).progress
    assert progress is not None and (progress.making, progress.done, progress.total) == ("edit", 0, 1)
    for refused in (lambda: editor.request(run.id, DARKER, None),
                    lambda: editor.use_cut(run.id, service.run_view(run).cuts[0].id)):
        with pytest.raises(InvalidState):
            refused()


def test_a_proposal_is_dropped_when_cancelled_or_when_the_video_changed(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    editor.request(run.id, SPIN, None)
    old = edit_of(service, run)
    editor.cancel(run.id, old.id)
    assert service.run_view(run).edit is None
    editor.request(run.id, SPIN, None)
    stale = edit_of(service, run)
    editor.request(run.id, DARKER, None)
    for edit in (old, stale):
        with pytest.raises(InvalidState):
            editor.confirm(run.id, edit.id, edit.quote, None, {})


def test_the_savings_sum_still_adds_up_after_a_remake(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    saved = tally(service.session, run, service.gate).saved
    editor.request(run.id, SPIN, None)
    confirm(editor, run)
    editor.render(run.id)
    after = tally(service.session, run, service.gate)
    assert after.saved == saved and after.baseline_actual is not None
    assert after.baseline_actual - after.spent == saved
    assert "changes" in (after.baseline_actual_formula or "")


# ---- a restart mid-remake ---------------------------------------------------------------


def test_a_restart_carries_on_without_buying_twice(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    shots = shots_of(service, run)
    editor.request(run.id, SPIN, None)
    confirm(editor, run)
    edit = edit_of(service, run)
    first = editor._buy(run, edit, shots[0], editor.steps(edit)[0])  # paid for, then the crash
    assert first.clip is not None
    service.session.add(Job(run_id=run.id, shot_id=shots[1].id, kind=JobKind.REMAKE, model="wan-3.0",
                            resolution="480p", seconds=4, prompt="p", quote=192,
                            state=JobState.SUBMITTING))
    service.session.commit()

    assert service.recover_after_restart() == [PendingRender(run.id, "edit")]
    editor.render(run.id)

    service.session.refresh(run)
    assert remakes(provider) == [shots[0].id, shots[2].id]
    done = edit_of(service, run)
    assert done.status == "done" and "Shot 2" in (done.message or "")
    assert [shot.status for shot in shots_of(service, run)] == [ShotStatus.FINAL_READY] * 3


# ---- a picture is looked at before its clip is bought -------------------------------------


class Looker:
    def __init__(self, wrong: str | None) -> None:
        self.wrong, self.asked = wrong, 0

    def still_wrong(self, before: Path | None, after: Path, wanted: str, run_id: str) -> str | None:
        assert before is not None and before != after and wanted == "make the can red"
        self.asked += 1
        return self.wrong


@pytest.mark.parametrize(("wrong", "cost"), [("the can is still black", 5), (None, 101)])
def test_a_picture_that_is_still_wrong_stops_before_the_clip(
    service: RunService, run: Run, provider: FakeVideoProvider, wrong: str | None, cost: int
) -> None:
    service.planner = PicturePlanner()
    looker = Looker(wrong)
    editor = FinalEditor(service, looker)
    before = spent(service, run)
    editor.request(run.id, "make the can red", shots_of(service, run)[0].id)
    confirm(editor, run)
    editor.render(run.id)
    assert looker.asked == 1
    assert spent(service, run) == before + cost
    assert len(remakes(provider)) == (0 if wrong else 1)
    message = edit_of(service, run).message or ""
    assert ("the can is still black" in message and "5 credits" in message) if wrong else not message


# ---- deleting a shot ----------------------------------------------------------------------


def test_deleting_a_shot_is_free_and_undoable(
    service: RunService, editor: FinalEditor, run: Run, provider: FakeVideoProvider
) -> None:
    first, second, third = shots_of(service, run)
    before, count = spent(service, run), len(provider.submitted_specs)
    full = clip_seconds(run.video_path or "") or 0

    editor.remove_shot(run.id, second.id)
    view = service.run_view(run)
    assert [shot.removed for shot in view.shots] == [False, True, False]
    assert view.shots[1].starts_at is None
    assert view.shots[2].starts_at == pytest.approx(full / 3, abs=0.2)
    assert clip_seconds(run.video_path or "") == pytest.approx(full * 2 / 3, abs=0.3)
    assert (spent(service, run), len(provider.submitted_specs)) == (before, count)
    assert [cut.note for cut in view.cuts] == ["Original", "Deleted shot 2"]

    with pytest.raises(InvalidState):  # it is gone from this version
        editor.request(run.id, DARKER, second.id)
    editor.request(run.id, DARKER, None)  # the others still change, and it stays gone
    assert service.run_view(run).shots[1].removed

    editor.use_cut(run.id, view.cuts[0].id)
    assert not any(shot.removed for shot in service.run_view(run).shots)

    editor.remove_shot(run.id, first.id)
    editor.remove_shot(run.id, second.id)
    with pytest.raises(InvalidState, match="at least one shot"):
        editor.remove_shot(run.id, third.id)


def test_a_shot_can_be_deleted_in_words(
    service: RunService, editor: FinalEditor, run: Run
) -> None:
    editor.request(run.id, "delete shot 2", None)
    assert [shot.removed for shot in service.run_view(run).shots] == [False, True, False]
    assert edit_of(service, run).status == "done"


# ---- over HTTP --------------------------------------------------------------------------


def test_the_whole_flow_over_http(client: TestClient) -> None:
    run = finish_run(client)
    base = f"/api/runs/{run['id']}"
    assert run["cuts"] == [] and run["edit"] is None

    darker = client.post(f"{base}/edits", json={"request": DARKER})
    assert darker.status_code == 201, darker.text
    body = darker.json()
    assert [(c["number"], c["current"]) for c in body["cuts"]] == [(1, False), (2, True)]
    assert body["video_url"] != run["video_url"]
    assert body["shots"][0]["final_url"] != run["shots"][0]["final_url"]
    assert client.get(body["video_url"]).status_code == 200
    assert client.get(body["shots"][0]["final_url"]).status_code == 200

    shot = body["shots"][0]
    edit = client.post(f"{base}/edits", json={"request": SPIN, "shot_id": shot["id"]}).json()["edit"]
    assert (edit["status"], edit["quote"], edit["new_cap"]) == ("proposed", 96, None)
    assert edit["shots"][0]["shot_id"] == shot["id"] and SPIN in edit["shots"][0]["prompt"]
    sent = client.post(f"{base}/edits/{edit['id']}/confirm",
                       json={"quote": 96, "new_cap": None, "prompts": {}})
    assert sent.status_code == 202, sent.text
    final = wait_until(client, run["id"], lambda r: r["edit"]["status"] == "done")
    assert [c["current"] for c in final["cuts"]] == [False, False, True]
    assert final["tally"]["spent"] == run["tally"]["spent"] + 96
    assert final["shots"][0]["remakes"] == 1

    fewer = client.post(f"{base}/shots/{shot['id']}/remove").json()
    assert [s["removed"] for s in fewer["shots"]] == [True, False, False]

    back = client.post(f"{base}/cuts/{final['cuts'][0]['id']}/use").json()
    assert back["cuts"][0]["current"] is True
    assert client.post(f"{base}/edits", json={"request": "  "}).status_code == 422
    assert client.post(f"{base}/edits", json={"request": "x" * 501}).status_code == 422


def test_each_shot_says_where_it_really_begins(client: TestClient) -> None:
    """The player seeks here. Planned seconds landed on the last frame of the shot before."""

    run = finish_run(client)
    starts = [shot["starts_at"] for shot in run["shots"]]
    media = client.app.state.settings.media_dir  # type: ignore[attr-defined]
    real = [clip_seconds(str(media / shot["final_url"].split("/api/media/")[1]))
            for shot in run["shots"]]
    assert all(real)
    assert starts == [0, round(real[0], 2), round(real[0] + real[1], 2)]  # type: ignore[operator, call-overload]

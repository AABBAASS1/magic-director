"""RunService: idea -> plan -> review renders -> finals -> video, every paid call via SpendGate.

Numbers come from the fake 3-shot plan (global constraints): shots 0 and 2 render directly
at 1080p (288 each), shot 1 drafts at 480p (192) and finals at 1080p (720).
"""

from datetime import timedelta
from pathlib import Path

import pytest
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.config import Settings
from app.planning.fake import FakePlanner
from app.providers.base import JobSpec, JobStatus
from app.providers.fake import FakeVideoProvider
from app.runs import service as service_module
from app.runs.models import (
    BudgetChange,
    Job,
    JobKind,
    JobState,
    Run,
    RunStatus,
    ShotRow,
    ShotStatus,
)
from app.runs.service import (
    ConfirmationRequired,
    InvalidSettings,
    InvalidState,
    RunService,
)
from app.runs.tally import tally
from app.spend.gate import SpendGate
from tests.runs.helpers import approve_and_accept, approve_as_shown

IDEA = "A 30-second ad for a reusable water bottle"


def shots_of(session: Session, run_id: str) -> list[ShotRow]:
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all()
    return sorted(rows, key=lambda shot: shot.index)


def jobs_of(session: Session, run_id: str) -> list[Job]:
    rows = session.exec(select(Job).where(Job.run_id == run_id)).all()
    return sorted(rows, key=lambda job: job.created_at)


def spent(session: Session, run_id: str) -> int:
    return sum(job.charged or 0 for job in jobs_of(session, run_id)
               if job.state == JobState.SUCCEEDED)


def run_to_drafts_ready(service: RunService) -> Run:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    return run


def finish(service: RunService, session: Session, run_id: str) -> None:
    for shot in shots_of(session, run_id):
        if shot.status == ShotStatus.DRAFT_READY:
            service.approve_shot(run_id, shot.id)
    service.finalize(run_id)
    service.render_finals(run_id)


def test_create_run_plans_and_forecasts(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)

    assert run.status == RunStatus.PLANNED
    assert run.plan_validated_at is not None
    assert run.budget == 2500
    assert run.final_resolution == "1080p"
    assert (run.reroll_rate, run.reroll_source) == (0.5, "assumption")
    shots = shots_of(session, run.id)
    assert [shot.policy for shot in shots] == ["direct", "draft", "direct"]
    assert all(shot.status == ShotStatus.PENDING for shot in shots)
    assert shots[1].policy_reason.startswith("Full quality (720) costs more than")
    assert run.forecast_json is not None
    assert tally(session, run, service.gate).predicted == 1877


def test_create_run_coming_soon(service: RunService, session: Session) -> None:
    run = service.create_run("A feature film about whales", None)

    assert run.status == RunStatus.COMING_SOON
    assert run.coming_soon_suggestion
    assert run.plan_validated_at is None
    assert run.plan_json is None
    assert shots_of(session, run.id) == []


def test_approve_is_idempotent(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)

    first = approve_as_shown(service, run.id)
    approved_at = first.run.approved_at
    second = approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    service.accept_anchor(run.id)
    service.render_drafts(run.id)

    assert (first.changed, second.changed) == (True, False)
    assert second.run.approved_at == approved_at
    jobs = jobs_of(session, run.id)
    assert len(jobs) == 4
    assert sorted(job.kind for job in jobs) == [
        JobKind.ANCHOR, JobKind.DRAFT, JobKind.FINAL, JobKind.FINAL]
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY


def test_full_demo_flow(
    session: Session, catalog: Catalog, settings: Settings, media_dir: Path
) -> None:
    # Real FakeVideoProvider (full 4 s clips), so assembly runs end to end on real renders.
    service = RunService(session, FakePlanner(), catalog,
                         SpendGate(FakeVideoProvider(catalog)), settings)
    run = run_to_drafts_ready(service)
    shots = shots_of(session, run.id)
    assert [shot.status for shot in shots] == [ShotStatus.DRAFT_READY] * 3
    # Direct shots store their full render as both the review and the final render.
    assert shots[0].final_job_id == shots[0].draft_job_id is not None
    assert shots[1].final_job_id is None
    review_job_ids = {job.id for job in jobs_of(session, run.id)}

    finish(service, session, run.id)

    session.refresh(run)
    assert run.status == RunStatus.FINAL_READY
    assert run.video_path == str(media_dir / run.id / "final.mp4")
    assert Path(run.video_path).stat().st_size > 0
    new_jobs = [job for job in jobs_of(session, run.id) if job.id not in review_job_ids]
    assert len(new_jobs) == 1
    assert (new_jobs[0].kind, new_jobs[0].shot_id) == (JobKind.FINAL, shots[1].id)
    assert spent(session, run.id) == 1493  # the 5-credit anchor image plus 1,488
    result = tally(session, run, service.gate)
    assert (result.spent, result.saved, result.basis) == (1493, -192, "actual")
    assert run.tally_json is not None
    assert '"basis":"actual"' in run.tally_json


def test_reject_regenerates_only_that_shot(service: RunService, session: Session) -> None:
    run = run_to_drafts_ready(service)
    shots = shots_of(session, run.id)
    before = {job.id for job in jobs_of(session, run.id)}

    rejected = service.reject_shot(run.id, shots[1].id)
    assert rejected.status == RunStatus.DRAFTING
    service.render_drafts(run.id)

    new_jobs = [job for job in jobs_of(session, run.id) if job.id not in before]
    assert len(new_jobs) == 1
    assert (new_jobs[0].kind, new_jobs[0].resolution, new_jobs[0].shot_id) == (
        JobKind.DRAFT, "480p", shots[1].id)
    for shot in shots:
        session.refresh(shot)
    assert [shot.draft_attempts for shot in shots] == [1, 2, 1]
    assert shots[1].draft_job_id == new_jobs[0].id
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY

    # A direct shot regenerates at full quality.
    before = {job.id for job in jobs_of(session, run.id)}
    service.reject_shot(run.id, shots[0].id)
    service.render_drafts(run.id)
    new_jobs = [job for job in jobs_of(session, run.id) if job.id not in before]
    assert len(new_jobs) == 1
    assert (new_jobs[0].kind, new_jobs[0].resolution, new_jobs[0].shot_id) == (
        JobKind.FINAL, "1080p", shots[0].id)
    session.refresh(shots[0])
    assert shots[0].final_job_id == shots[0].draft_job_id == new_jobs[0].id


def test_budget_too_small_pauses_and_resume_after_raise(
    service: RunService, session: Session
) -> None:
    run = service.create_run(IDEA, None)
    service.update_plan_settings(run.id, budget=300, final_resolution=None)
    approve_and_accept(service, run.id)

    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET
    assert run.pause_needed == 192
    assert run.pause_reason == "Next render needs 192 credits but only 7 remain in the budget."
    assert len(jobs_of(session, run.id)) == 2  # the anchor image, then one shot
    assert [shot.status for shot in shots_of(session, run.id)] == [
        ShotStatus.DRAFT_READY, ShotStatus.PENDING, ShotStatus.PENDING]

    resumed = service.raise_budget(run.id, 2500, confirm=True)
    assert resumed.changed is True
    assert resumed.run.status == RunStatus.DRAFTING
    assert (resumed.run.pause_needed, resumed.run.pause_reason, resumed.run.paused_from) == (
        None, None, None)
    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY
    assert len(jobs_of(session, run.id)) == 4  # the anchor image and three shots
    changes = session.exec(select(BudgetChange).where(BudgetChange.run_id == run.id)).all()
    assert [(c.old_budget, c.new_budget) for c in changes] == [(2500, 300), (300, 2500)]


def test_final_failure_retries_only_that_shot(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = run_to_drafts_ready(service)
    shots = shots_of(session, run.id)
    before = {job.id for job in jobs_of(session, run.id)}

    provider.fail_next = 1
    finish(service, session, run.id)

    session.refresh(run)
    assert run.status == RunStatus.FINAL_READY
    new_jobs = [job for job in jobs_of(session, run.id) if job.id not in before]
    assert {job.shot_id for job in new_jobs} == {shots[1].id}
    assert [job.kind for job in new_jobs] == [JobKind.FINAL, JobKind.FINAL]
    assert [job.state for job in new_jobs] == [JobState.FAILED, JobState.SUCCEEDED]
    assert new_jobs[0].charged is None
    assert spent(session, run.id) == 1493


def test_final_failing_twice_fails_shot_and_run(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = run_to_drafts_ready(service)
    shots = shots_of(session, run.id)

    provider.fail_next = 2
    finish(service, session, run.id)

    session.refresh(run)
    session.refresh(shots[1])
    assert run.status == RunStatus.FAILED
    assert run.pause_reason == "Shot 2's final render failed twice, so the run stopped."
    assert shots[1].status == ShotStatus.FAILED
    assert run.video_path is None


def test_raise_budget_requires_confirm(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)

    with pytest.raises(ConfirmationRequired):
        service.raise_budget(run.id, 3000, confirm=False)

    session.refresh(run)
    assert run.budget == 2500
    assert session.exec(select(BudgetChange)).all() == []


def test_failed_review_render_marks_only_that_shot(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_anchor(run.id)  # so the failure below hits shot 0, not the anchor image
    provider.fail_next = 1  # the first review render (shot 0) fails

    service.render_drafts(run.id)

    shots = shots_of(session, run.id)
    assert [shot.status for shot in shots] == [
        ShotStatus.FAILED, ShotStatus.DRAFT_READY, ShotStatus.DRAFT_READY]
    assert [shot.draft_attempts for shot in shots] == [0, 1, 1]
    # No shot still owes a render, so the run is reviewable (the UI offers Regenerate).
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY

    # Finalizing is refused while a shot is FAILED, even with the others approved.
    service.approve_shot(run.id, shots[1].id)
    service.approve_shot(run.id, shots[2].id)
    with pytest.raises(InvalidState):
        service.finalize(run.id)

    # A failed shot is retried by rejecting it (Regenerate).
    rejected = service.reject_shot(run.id, shots[0].id)
    assert rejected.status == RunStatus.DRAFTING
    service.render_drafts(run.id)
    session.refresh(shots[0])
    assert shots[0].status == ShotStatus.DRAFT_READY
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY


def test_resume_after_raise_does_not_rerender_failed_shot(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    service.update_plan_settings(run.id, budget=300, final_resolution=None)
    approve_and_accept(service, run.id)
    service.render_anchor(run.id)  # so the failure below hits shot 0, not the anchor image
    provider.fail_next = 1  # shot 0 fails (no charge); shot 1 (192) fits; shot 2 (288) doesn't

    service.render_drafts(run.id)
    session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET
    assert run.pause_needed == 288
    shots = shots_of(session, run.id)
    assert shots[0].status == ShotStatus.FAILED

    service.raise_budget(run.id, 2500, confirm=True)
    service.render_drafts(run.id)

    shot0_jobs = [job for job in jobs_of(session, run.id) if job.shot_id == shots[0].id]
    assert len(shot0_jobs) == 1  # the FAILED shot waits for the user's Regenerate
    assert [shot.status for shot in shots_of(session, run.id)] == [
        ShotStatus.FAILED, ShotStatus.DRAFT_READY, ShotStatus.DRAFT_READY]
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY


@pytest.mark.parametrize("new_budget", [2000, 2500])
def test_raise_budget_must_go_up(service: RunService, session: Session, new_budget: int) -> None:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)

    with pytest.raises(InvalidSettings) as refused:
        service.raise_budget(run.id, new_budget, confirm=True)

    assert str(refused.value) == "A raise must be higher than the current budget of 2,500 credits."
    session.refresh(run)
    assert run.budget == 2500
    assert session.exec(select(BudgetChange)).all() == []


@pytest.mark.parametrize("failure", ["timeout", "ambiguous_submit"])
def test_final_with_unknown_outcome_is_not_retried(
    service: RunService,
    session: Session,
    provider: FakeVideoProvider,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: str,
) -> None:
    run = run_to_drafts_ready(service)
    shots = shots_of(session, run.id)
    before = {job.id for job in jobs_of(session, run.id)}
    if failure == "timeout":
        monkeypatch.setattr(service_module, "MAX_WAIT_SECONDS", 0.0)
        monkeypatch.setattr(provider, "poll", lambda provider_job_id: JobStatus(
            state="running", credits_charged=None, error=None))
        held_state = JobState.SUBMITTED
    else:
        def submit_times_out(spec: JobSpec) -> str:
            raise TimeoutError("connection reset mid-submit")
        monkeypatch.setattr(provider, "submit", submit_times_out)
        held_state = JobState.SUBMITTING

    finish(service, session, run.id)

    new_jobs = [job for job in jobs_of(session, run.id) if job.id not in before]
    assert len(new_jobs) == 1  # no second paid final while the first may still charge
    assert (new_jobs[0].shot_id, new_jobs[0].state) == (shots[1].id, held_state)
    session.refresh(run)
    session.refresh(shots[1])
    assert run.status == RunStatus.FAILED
    assert shots[1].status == ShotStatus.FAILED
    assert run.pause_reason is not None and "outcome is unknown" in run.pause_reason
    assert tally(session, run, service.gate).reserved == 720
    assert any(shots[1].id in record.getMessage() for record in caplog.records
               if record.levelname == "WARNING")


def test_overcharge_freezes_run(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    provider.overcharge_next = 10  # shot 0 costs 298 instead of 288

    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET
    assert run.pause_needed is None
    assert run.pause_reason == (
        "The provider charged more than it quoted, so spending is frozen for this run.")
    assert tally(session, run, service.gate).overrun == 10
    with pytest.raises(InvalidState):
        service.raise_budget(run.id, 5000, confirm=True)


class StuckProvider(FakeVideoProvider):
    """A provider whose clips never finish (the anchor still does)."""

    def poll(self, provider_job_id: str) -> JobStatus:
        if self._jobs[provider_job_id].kind == JobKind.ANCHOR:
            return super().poll(provider_job_id)
        return JobStatus(state="running", credits_charged=None, error=None)


def test_render_that_never_finishes_keeps_credits_held(
    session: Session, catalog: Catalog, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service_module, "MAX_WAIT_SECONDS", 0.0)
    gate = SpendGate(StuckProvider(catalog))
    service = RunService(session, FakePlanner(), catalog, gate, settings)
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)

    service.render_drafts(run.id)

    assert all(shot.status == ShotStatus.FAILED for shot in shots_of(session, run.id))
    clips = [job for job in jobs_of(session, run.id) if job.kind != JobKind.ANCHOR]
    assert all(job.state == JobState.SUBMITTED for job in clips)
    assert tally(session, run, gate).reserved == 288 + 192 + 288
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY  # not stranded in DRAFTING


def test_wrong_state_is_rejected(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)

    with pytest.raises(InvalidState):
        service.finalize(run.id)
    approve_and_accept(service, run.id)
    with pytest.raises(InvalidState):
        service.update_plan_settings(run.id, budget=3000, final_resolution=None)


def test_update_plan_settings_recomputes_policy(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)

    updated = service.update_plan_settings(run.id, budget=None, final_resolution="720p")

    assert updated.final_resolution == "720p"
    assert updated.budget == 2500
    # At 720p every shot is at most 3x its draft, so nothing drafts.
    assert [shot.policy for shot in shots_of(session, run.id)] == ["direct", "direct", "direct"]
    assert session.exec(select(BudgetChange)).all() == []


# ---- transitions decided by a conditional UPDATE (double clicks across sessions) -------


def second_service(service: RunService) -> RunService:
    """A RunService on its own session, like a second overlapping HTTP request."""
    other = Session(service.session.get_bind())
    return RunService(other, service.planner, service.catalog, service.gate, service.settings)


def test_approve_from_a_stale_session_does_not_claim_the_transition(
    service: RunService, session: Session
) -> None:
    run = service.create_run(IDEA, None)
    other = second_service(service)
    other.get_run(run.id)  # loaded while still PLANNED, as an overlapping request would

    mine = approve_as_shown(service, run.id)
    theirs = approve_as_shown(other, run.id)

    assert (mine.changed, theirs.changed) == (True, False)
    assert theirs.run.status == RunStatus.DRAFTING
    other.session.close()


def test_approve_coming_soon_is_invalid_state(service: RunService) -> None:
    run = service.create_run("A feature film about a lighthouse keeper", None)

    with pytest.raises(InvalidState, match="PLANNED"):
        approve_as_shown(service, run.id)


def test_finalize_reports_whether_it_made_the_transition(
    service: RunService, session: Session
) -> None:
    run = run_to_drafts_ready(service)
    for shot in shots_of(session, run.id):
        service.approve_shot(run.id, shot.id)
    other = second_service(service)
    other.get_run(run.id)  # stale DRAFTS_READY copy

    mine = service.finalize(run.id)
    theirs = other.finalize(run.id)

    assert (mine.changed, theirs.changed) == (True, False)
    assert theirs.run.status == RunStatus.FINALIZING
    other.session.close()


def test_raise_budget_resumes_only_once(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    service.update_plan_settings(run.id, budget=300, final_resolution=None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    other = second_service(service)
    other.get_run(run.id)  # stale PAUSED_BUDGET copy

    mine = service.raise_budget(run.id, 2500, confirm=True)
    theirs = other.raise_budget(run.id, 3000, confirm=True)

    assert (mine.changed, theirs.changed) == (True, False)
    assert theirs.run.status == RunStatus.DRAFTING
    assert theirs.run.budget == 3000
    other.session.close()


def test_raise_budget_without_a_pause_changes_no_status(
    service: RunService, session: Session
) -> None:
    run = run_to_drafts_ready(service)

    raised = service.raise_budget(run.id, 3000, confirm=True)

    assert raised.changed is False
    assert raised.run.status == RunStatus.DRAFTS_READY
    assert raised.run.budget == 3000


def test_recent_runs_newest_first_with_spend(service: RunService, session: Session) -> None:
    older = service.create_run(IDEA, None)
    newer = service.create_run("A feature film about whales", None)
    # Pin the order: two runs made in the same microsecond would otherwise tie.
    older.created_at = newer.created_at - timedelta(seconds=5)
    session.commit()
    approve_and_accept(service, older.id)
    service.render_drafts(older.id)

    recent = service.recent_runs(limit=10)

    assert [r.id for r in recent] == [newer.id, older.id]
    assert recent[0].status == "COMING_SOON"
    assert recent[0].spent == 0
    assert recent[1].budget == 2500
    # The same ledger figure the tally shows, and not zero: renders were charged.
    assert recent[1].spent == tally(session, older, service.gate).spent > 0
    assert recent[1].created_at == older.created_at


def test_recent_runs_trims_the_idea_and_honours_limit(
    service: RunService, session: Session
) -> None:
    for _ in range(3):
        service.create_run("y" * 300, None)

    recent = service.recent_runs(limit=2)

    assert len(recent) == 2
    assert recent[0].idea == "y" * 120


def test_recent_runs_empty(service: RunService) -> None:
    assert service.recent_runs(limit=10) == []

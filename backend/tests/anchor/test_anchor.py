"""Anchor frame: one still image, made through the SpendGate or uploaded, then every shot
renders image-to-video from it."""

import sqlite3
import struct
import threading
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from sqlmodel import Session, select

from app.anchor.upload import InvalidUpload, validate_upload
from app.catalog.catalog import Catalog
from app.db import init_db, make_engine
from app.forecast.forecast import Forecast
from app.job_kind import ANCHOR_SHOT_ID
from app.providers.base import JobSpec
from app.providers.fake import FakeVideoProvider
from app.runs import service as service_module
from app.runs.models import Job, JobKind, JobState, Run, RunStatus, ShotRow, ShotStatus
from app.runs.service import InvalidState, RunService
from app.runs.tally import tally
from tests.runs.helpers import approve_as_shown

IDEA = "A 30-second ad for a reusable water bottle"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64
MB = 1024 * 1024


def anchor_jobs(session: Session, run: Run) -> list[Job]:
    jobs = session.exec(select(Job).where(Job.run_id == run.id, Job.kind == JobKind.ANCHOR)).all()
    return sorted(jobs, key=lambda job: job.created_at)


def specs_of(provider: FakeVideoProvider, kind: JobKind) -> list[JobSpec]:
    return [spec for spec in provider.submitted_specs if spec.kind == kind]


# ---- upload validation ----------------------------------------------------------------


@pytest.mark.parametrize(
    ("data", "why"),
    [
        (b"GIF89a" + b"\x00" * 64, "gif"),
        (b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', "svg"),
        (b"MZ\x90\x00" + b"\x00" * 64, "exe renamed .png"),
        (b"", "empty"),
        (PNG + b"\x00" * (11 * MB), "11 MB"),
    ],
)
def test_anchor_upload_validation(data: bytes, why: str) -> None:
    with pytest.raises(InvalidUpload):
        validate_upload(data, max_mb=10)


def test_valid_uploads_report_their_kind() -> None:
    assert validate_upload(PNG, max_mb=10) == "png"
    assert validate_upload(JPEG, max_mb=10) == "jpeg"


def test_upload_at_exactly_the_limit_is_accepted() -> None:
    assert validate_upload(PNG + b"\x00" * (10 * MB - len(PNG)), max_mb=10) == "png"
    with pytest.raises(InvalidUpload):
        validate_upload(PNG + b"\x00" * (10 * MB - len(PNG) + 1), max_mb=10)


# ---- the fake provider ----------------------------------------------------------------


def test_fake_provider_anchor_is_a_real_9_16_png(catalog: Catalog, tmp_path: Path) -> None:
    provider = FakeVideoProvider(catalog)
    spec = JobSpec(shot_id=ANCHOR_SHOT_ID, kind=JobKind.ANCHOR, model="z-image-turbo",
                   resolution="640px", seconds=0, prompt="a bottle")
    assert provider.quote(spec) == 5
    path = provider.fetch(provider.submit(spec), tmp_path / "anchor.png")
    data = path.read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n")
    assert struct.unpack(">II", data[16:24]) == (540, 960)
    assert validate_upload(data, max_mb=10) == "png"


# ---- generated anchor through the gate ------------------------------------------------


def test_anchor_rendered_once_before_drafts_through_gate(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)

    service.render_drafts(run.id)
    service.render_drafts(run.id)  # a repeated pass must not buy a second anchor

    (job,) = anchor_jobs(session, run)
    assert (job.state, job.quote, job.charged) == (JobState.SUCCEEDED, 5, 5)
    # Made first: the first submit the provider ever saw was the anchor.
    assert provider.submitted_specs[0].kind == JobKind.ANCHOR
    session.refresh(run)
    assert run.anchor_path == job.video_path
    assert run.anchor_path is not None
    assert Path(run.anchor_path).read_bytes().startswith(b"\x89PNG")
    assert Path(run.anchor_path).parent == service.settings.media_dir / run.id
    # The pass stops here: the user looks at the anchor before any draft is bought.
    assert run.status == RunStatus.ANCHOR_READY
    assert [s.kind for s in provider.submitted_specs] == [JobKind.ANCHOR]
    assert tally(session, run, service.gate).spent == 5
    # Counted like any other job: it is in spent, and so in the tally.
    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    assert tally(session, run, service.gate).spent == 5 + 192 + 288 + 288


def test_every_shot_uses_anchor_image(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    for shot in session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all():
        service.approve_shot(run.id, shot.id)
    service.finalize(run.id)
    service.render_finals(run.id)

    session.refresh(run)
    assert run.status == RunStatus.FINAL_READY
    videos = [s for s in provider.submitted_specs if s.kind != JobKind.ANCHOR]
    assert len(videos) == 4  # 3 review renders + 1 final of the drafted shot
    assert {spec.image_path for spec in videos} == {run.anchor_path}
    assert run.anchor_path is not None


def test_actual_baseline_includes_the_anchor_so_the_subtraction_still_checks(
    service: RunService, session: Session
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    for shot in session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all():
        service.approve_shot(run.id, shot.id)
    service.finalize(run.id)
    service.render_finals(run.id)

    result = tally(session, run, service.gate)
    assert result.baseline_actual is not None
    assert result.baseline_actual - result.spent == result.saved
    assert result.baseline_actual_formula is not None
    assert "anchor image 5" in result.baseline_actual_formula


def test_forecast_pins_with_the_anchor(service: RunService) -> None:
    run = service.create_run(IDEA, None)
    stored = Forecast.model_validate_json(run.forecast_json or "")
    assert (stored.anchor, stored.total, stored.baseline, stored.saved) == (5, 1877, 1949, 72)


def test_anchor_that_does_not_fit_pauses_before_anything_is_sent(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    service.update_plan_settings(run.id, budget=3, final_resolution=None)
    approve_as_shown(service, run.id)

    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET
    assert run.paused_from == RunStatus.DRAFTING.value
    assert provider.submitted_specs == []
    assert session.exec(select(Job)).all() == []


def test_a_failed_anchor_fails_the_run_with_no_charge_and_no_drafts(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    provider.fail_next = 1

    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.FAILED
    assert run.pause_reason is not None and "anchor" in run.pause_reason.lower()
    assert [kind for kind in (s.kind for s in provider.submitted_specs)] == [JobKind.ANCHOR]
    assert service.gate.ledger_for(session, run).spent == 0
    assert service.gate.ledger_for(session, run).reserved_total == 0


def test_a_succeeded_anchor_job_is_adopted_not_bought_again(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    """A crash between the job succeeding and the run saving its anchor_path."""
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    service.render_anchor(run.id)
    session.refresh(run)
    saved = run.anchor_path
    run.anchor_path = None  # the crash lost this write
    run.status = RunStatus.DRAFTING  # and the move to ANCHOR_READY
    session.commit()

    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY
    assert run.anchor_path == saved
    assert len(anchor_jobs(session, run)) == 1


# ---- uploaded anchor ------------------------------------------------------------------


def test_uploaded_anchor_costs_nothing(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    before = Forecast.model_validate_json(run.forecast_json or "")
    assert before.total == 1877

    run = service.use_uploaded_anchor(run.id, PNG)

    after = Forecast.model_validate_json(run.forecast_json or "")
    assert (after.anchor, after.total, after.baseline, after.saved) == (0, 1872, 1944, 72)
    assert "5" not in after.anchor_formula.split("=")[-1]
    assert run.anchor_source == "uploaded"
    assert run.anchor_path is not None
    stored = Path(run.anchor_path)
    assert stored.read_bytes() == PNG
    assert stored.parent == service.settings.media_dir / run.id
    assert stored.name.startswith("anchor-") and stored.suffix == ".png"

    approve_as_shown(service, run.id)
    service.render_drafts(run.id)

    assert anchor_jobs(session, run) == []
    assert specs_of(provider, JobKind.ANCHOR) == []
    videos = [s for s in provider.submitted_specs if s.kind != JobKind.ANCHOR]
    assert {spec.image_path for spec in videos} == {run.anchor_path}
    assert service.gate.ledger_for(session, run).spent == 192 + 288 + 288


def test_jpeg_upload_is_stored_as_jpg(service: RunService) -> None:
    run = service.use_uploaded_anchor(service.create_run(IDEA, None).id, JPEG)
    assert run.anchor_path is not None and run.anchor_path.endswith(".jpg")


def test_an_invalid_upload_changes_nothing_and_keeps_no_file(service: RunService) -> None:
    run = service.create_run(IDEA, None)
    before = run.forecast_json
    with pytest.raises(InvalidUpload):
        service.use_uploaded_anchor(run.id, b"GIF89a" + b"\x00" * 64)
    service.session.refresh(run)
    assert run.forecast_json == before
    assert run.anchor_path is None
    assert not (service.settings.media_dir / run.id).exists()


def test_upload_replaces_an_earlier_upload_and_removes_its_file(service: RunService) -> None:
    run = service.use_uploaded_anchor(service.create_run(IDEA, None).id, PNG)
    first = Path(run.anchor_path or "")
    run = service.use_uploaded_anchor(run.id, JPEG)
    assert not first.exists()
    assert Path(run.anchor_path or "").read_bytes() == JPEG


def test_upload_is_refused_once_the_run_is_approved(service: RunService) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    with pytest.raises(InvalidState):
        service.use_uploaded_anchor(run.id, PNG)
    assert not (service.settings.media_dir / run.id).exists()


def test_settings_and_brief_edits_keep_the_uploaded_anchor_out_of_the_price(
    service: RunService,
) -> None:
    run = service.use_uploaded_anchor(service.create_run(IDEA, None).id, PNG)
    run = service.update_plan_settings(run.id, budget=2000, final_resolution=None)
    assert Forecast.model_validate_json(run.forecast_json or "").total == 1872


# ---- the anchor checkpoint ------------------------------------------------------------


def to_anchor_ready(service: RunService, run: Run) -> None:
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    service.session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY


def test_approve_renders_only_the_anchor_then_waits_for_the_user(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)

    assert [s.kind for s in provider.submitted_specs] == [JobKind.ANCHOR]
    assert all(shot.status == ShotStatus.PENDING
               for shot in session.exec(select(ShotRow).where(ShotRow.run_id == run.id)))
    service.render_drafts(run.id)  # a stray pass must not start drafts either
    assert len(provider.submitted_specs) == 1
    assert service.run_view(run).anchor_can_regenerate is True


def test_accept_moves_to_drafting_once_and_the_drafts_pass_then_runs(
    service: RunService, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)

    first = service.accept_anchor(run.id)
    again = service.accept_anchor(run.id)  # a double click

    assert (first.changed, first.run.status) == (True, RunStatus.DRAFTING)
    assert again.changed is False
    service.render_drafts(run.id)
    service.session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY
    assert service.accept_anchor(run.id).changed is False  # still a no-op later
    assert service.run_view(run).anchor_can_regenerate is False


def test_accept_is_refused_when_there_is_no_anchor_to_accept(service: RunService) -> None:
    run = service.create_run(IDEA, None)
    with pytest.raises(InvalidState):  # PLANNED
        service.accept_anchor(run.id)
    approve_as_shown(service, run.id)
    with pytest.raises(InvalidState):  # DRAFTING, anchor not made yet
        service.accept_anchor(run.id)


def test_regenerate_is_priced_through_the_gate_and_allowed_once(
    service: RunService, session: Session
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)
    first = (anchor_jobs(session, run)[0]).video_path

    result = service.regenerate_anchor(run.id)
    assert result.changed
    assert service.run_view(run).anchor_can_regenerate is False
    service.render_drafts(run.id)  # re-renders the anchor and stops again

    session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY
    jobs = anchor_jobs(session, run)
    assert [job.state for job in jobs] == [JobState.SUCCEEDED, JobState.SUCCEEDED]
    assert service.gate.ledger_for(session, run).spent == 10
    assert run.anchor_path == jobs[1].video_path != first
    assert service.run_view(run).anchor_can_regenerate is False  # the one regenerate is used

    with pytest.raises(InvalidState):
        service.regenerate_anchor(run.id)

    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    assert service.gate.ledger_for(session, run).spent == 10 + 192 + 288 + 288


def test_regenerate_is_refused_outside_anchor_ready(service: RunService, session: Session) -> None:
    run = service.create_run(IDEA, None)
    with pytest.raises(InvalidState):  # PLANNED
        service.regenerate_anchor(run.id)
    to_anchor_ready(service, run)
    service.accept_anchor(run.id)
    with pytest.raises(InvalidState):  # accepted
        service.regenerate_anchor(run.id)
    service.render_drafts(run.id)
    with pytest.raises(InvalidState):  # drafts done
        service.regenerate_anchor(run.id)
    assert len(anchor_jobs(session, run)) == 1


def test_regenerate_is_refused_for_an_uploaded_anchor(service: RunService) -> None:
    run = service.use_uploaded_anchor(service.create_run(IDEA, None).id, PNG)
    approve_as_shown(service, run.id)
    with pytest.raises(InvalidState):
        service.regenerate_anchor(run.id)


def test_an_uploaded_anchor_skips_the_checkpoint(
    service: RunService, provider: FakeVideoProvider
) -> None:
    run = service.use_uploaded_anchor(service.create_run(IDEA, None).id, PNG)
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    service.session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY
    assert service.run_view(run).anchor_can_regenerate is False


def test_regenerate_that_does_not_fit_the_budget_pauses_and_resumes_at_the_anchor_step(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    service.update_plan_settings(run.id, budget=7, final_resolution=None)
    to_anchor_ready(service, run)
    service.regenerate_anchor(run.id)

    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET
    assert service.gate.ledger_for(session, run).spent == 5
    assert len(anchor_jobs(session, run)) == 1
    assert all(shot.status == ShotStatus.PENDING
               for shot in session.exec(select(ShotRow).where(ShotRow.run_id == run.id)))

    # Resume: back to the anchor step, never on to drafts the user has not accepted.
    resumed = service.raise_budget(run.id, 2500, confirm=True)
    assert resumed.changed
    service.render_drafts(run.id)
    session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY
    assert [s.kind for s in provider.submitted_specs] == [JobKind.ANCHOR, JobKind.ANCHOR]
    assert run.anchor_regenerated is True


def test_a_first_anchor_that_does_not_fit_resumes_at_the_anchor_step(
    service: RunService, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    service.update_plan_settings(run.id, budget=3, final_resolution=None)
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    service.session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET

    service.raise_budget(run.id, 2500, confirm=True)
    service.render_drafts(run.id)

    service.session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY
    assert [s.kind for s in provider.submitted_specs] == [JobKind.ANCHOR]


def test_the_budget_can_be_raised_while_the_anchor_waits(service: RunService) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)
    result = service.raise_budget(run.id, run.budget + 100, confirm=True)
    assert result.changed is False
    service.session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY


# ---- restart --------------------------------------------------------------------------


def test_a_restart_with_an_anchor_of_unknown_outcome_fails_the_run_and_holds_credits(
    service: RunService, session: Session
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    session.add(Job(run_id=run.id, shot_id=ANCHOR_SHOT_ID, kind=JobKind.ANCHOR,
                    model="z-image-turbo", resolution="640px", seconds=0, prompt="p", quote=5,
                    state=JobState.SUBMITTED, provider_job_id="lost"))
    session.commit()

    pending = service.recover_after_restart()

    session.refresh(run)
    assert pending == []
    assert run.status == RunStatus.FAILED
    assert run.pause_reason is not None and "anchor" in run.pause_reason.lower()
    assert service.gate.ledger_for(session, run).reserved_total == 5


def test_a_restart_leaves_a_run_waiting_at_the_anchor_where_it_is(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)

    pending = service.recover_after_restart()

    session.refresh(run)
    assert pending == []
    assert run.status == RunStatus.ANCHOR_READY
    assert len(provider.submitted_specs) == 1


def test_a_restart_before_the_anchor_was_made_makes_it_and_still_stops_for_the_user(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)  # DRAFTING, anchor not made yet, nothing held

    pending = service.recover_after_restart()
    assert [(p.run_id, p.kind) for p in pending] == [(run.id, "drafts")]
    service.render_drafts(run.id)

    session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY
    assert [s.kind for s in provider.submitted_specs] == [JobKind.ANCHOR]


def test_a_legacy_run_with_no_brief_never_buys_an_anchor(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    """A run made before Phase 2 has no brief; it renders as it always did, anchor-free."""
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)  # DRAFTING, anchor not made yet
    run.brief_json = None  # what a pre-Phase-2 row looks like
    session.commit()

    pending = service.recover_after_restart()
    assert [(p.run_id, p.kind) for p in pending] == [(run.id, "drafts")]
    service.render_drafts(run.id)

    session.refresh(run)
    assert anchor_jobs(session, run) == []
    assert specs_of(provider, JobKind.ANCHOR) == []
    assert run.status != RunStatus.ANCHOR_READY
    assert run.status == RunStatus.DRAFTS_READY


# ---- the checkpoint cannot be skipped ---------------------------------------------------
#
# Invariant: no draft or final job is ever submitted for a run whose generated anchor the
# user has not accepted. It must hold even for a database a crash left half-written.


def second_service(service: RunService, session: Session) -> RunService:
    """Another request: its own session on the same database, the same gate and planner."""
    other = Session(session.get_bind())
    return RunService(other, service.planner, service.catalog, service.gate, service.settings)


def draft_like_specs(provider: FakeVideoProvider) -> list[JobSpec]:
    return [s for s in provider.submitted_specs if s.kind != JobKind.ANCHOR]


def test_the_anchor_and_the_checkpoint_are_saved_together(
    service: RunService, session: Session
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)

    assert service.render_anchor(run.id) is True

    session.refresh(run)  # no pass has to finish: the anchor never exists without the stop
    assert (run.status, run.anchor_path is not None) == (RunStatus.ANCHOR_READY, True)
    assert run.anchor_accepted is False


def test_drafting_with_an_unaccepted_generated_anchor_buys_nothing_and_stops(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)
    run.status = RunStatus.DRAFTING  # the state an older crash left behind
    session.commit()

    service.render_drafts(run.id)

    session.refresh(run)
    assert draft_like_specs(provider) == []
    assert run.status == RunStatus.ANCHOR_READY
    assert service.accept_anchor(run.id).changed is True  # and the user can still accept


def test_a_restart_with_the_anchor_saved_but_not_the_stop_buys_no_draft(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)
    run.status = RunStatus.DRAFTING  # crash between "anchor saved" and "ANCHOR_READY"
    session.commit()

    pending = service.recover_after_restart()
    for item in pending:
        service.render_drafts(item.run_id)

    session.refresh(run)
    assert draft_like_specs(provider) == []
    assert run.status == RunStatus.ANCHOR_READY


def test_a_restart_in_the_adopted_anchor_path_buys_no_draft(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)
    run.anchor_path = None  # the job finished, the run never recorded it
    run.status = RunStatus.DRAFTING
    session.commit()

    for item in service.recover_after_restart():
        service.render_drafts(item.run_id)

    session.refresh(run)
    assert draft_like_specs(provider) == []
    assert len(anchor_jobs(session, run)) == 1  # adopted, not bought again
    assert (run.status, run.anchor_path is not None) == (RunStatus.ANCHOR_READY, True)


def test_an_uploaded_anchor_counts_as_accepted(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    service.use_uploaded_anchor(run.id, PNG)
    session.refresh(run)
    assert run.anchor_accepted is True


def test_a_second_pass_finds_the_claim_and_does_not_buy_the_anchor_twice(
    service: RunService, session: Session, provider: FakeVideoProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    other = second_service(service, session)
    seen: list[bool] = []
    real_prompt = service_module.anchor_prompt

    def prompt_then_race(*args: Any, **kwargs: Any) -> str:
        if not seen:  # a second pass starts after the first claimed, before it submits
            seen.append(other.render_anchor(run.id))
        return real_prompt(*args, **kwargs)

    monkeypatch.setattr(service_module, "anchor_prompt", prompt_then_race)
    service.render_anchor(run.id)

    assert seen == [False]
    assert len(specs_of(provider, JobKind.ANCHOR)) == 1
    assert len(anchor_jobs(session, run)) == 1


def test_a_restart_releases_an_anchor_claim_that_never_submitted(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    run.anchor_claimed = True  # claimed, then the process died before submitting
    session.commit()

    for item in service.recover_after_restart():
        service.render_drafts(item.run_id)

    session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY
    assert len(specs_of(provider, JobKind.ANCHOR)) == 1


def test_a_budget_pause_releases_the_claim_so_a_resume_can_buy(
    service: RunService, session: Session
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    run.budget = 2  # cannot afford the anchor
    session.commit()
    service.render_drafts(run.id)
    session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET
    assert run.anchor_claimed is False


def test_two_accepts_change_the_state_once_and_start_one_pass(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = service.create_run(IDEA, None)
    to_anchor_ready(service, run)
    run_id = run.id  # plain value: threads must not read the outer session's ORM objects
    services = [second_service(service, session), second_service(service, session)]
    barrier = threading.Barrier(2)
    results: list[bool] = []

    def click(svc: RunService) -> None:
        barrier.wait()
        results.append(svc.accept_anchor(run_id).changed)

    threads = [threading.Thread(target=click, args=(svc,)) for svc in services]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(results) == [False, True]  # the route starts a pass only for the True
    session.refresh(run)
    assert run.anchor_accepted is True and run.status == RunStatus.DRAFTING
    service.render_drafts(run.id)
    assert len([s for s in provider.submitted_specs if s.kind == JobKind.DRAFT]) > 0
    assert len(specs_of(provider, JobKind.ANCHOR)) == 1


# ---- databases made before the anchor existed -----------------------------------------


def test_old_databases_gain_the_anchor_columns(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'old.db'}"
    engine = make_engine(url)
    init_db(engine)
    with engine.begin() as connection:
        for column in ("anchor_path", "anchor_source", "anchor_regenerated",
                       "anchor_accepted", "anchor_claimed", "previews_accepted"):
            connection.execute(text(f"ALTER TABLE run DROP COLUMN {column}"))
        connection.execute(text("ALTER TABLE shotrow DROP COLUMN still_done"))
        connection.execute(text("ALTER TABLE job DROP COLUMN finished_at"))
        connection.execute(text("ALTER TABLE llmcall DROP COLUMN seconds"))
        connection.execute(text(
            "INSERT INTO run (id, created_at, idea, status, budget, final_resolution, "
            "reroll_rate, reroll_source, overrun) VALUES ('old', '2026-01-01', 'i', 'FINAL_READY', "
            "2500, '1080p', 0.5, 'assumption', 0)"
        ))
    init_db(make_engine(url))  # the upgrade

    with Session(make_engine(url)) as session:
        old = session.get(Run, "old")
        assert old is not None
        assert (old.anchor_path, old.anchor_source, old.anchor_regenerated) == (
            None, "generated", False)
        assert old.previews_accepted is False
        assert session.exec(select(Job.finished_at)).all() == []
    assert sqlite3.connect(tmp_path / "old.db").execute("select count(*) from run").fetchone() == (1,)


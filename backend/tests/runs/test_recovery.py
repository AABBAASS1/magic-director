"""RunService.recover_after_restart: a run caught mid-render by a restart can continue.

The crash is simulated by editing rows the way a killed process would leave them: a
shot marked DRAFTING / FINALIZING and, maybe, a job still holding its credits.
"""

from sqlmodel import Session, select

from app.runs.models import Job, JobKind, JobState, Run, RunStatus, ShotRow, ShotStatus
from app.runs.service import PendingRender, RunService
from app.spend.gate import SpendGate
from tests.runs.helpers import approve_and_accept

IDEA = "A 30-second ad for a reusable water bottle"


def shots_of(session: Session, run_id: str) -> list[ShotRow]:
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all()
    return sorted(rows, key=lambda shot: shot.index)


def held_job(session: Session, run: Run, shot: ShotRow, kind: JobKind, quote: int) -> Job:
    """A job the provider has (SUBMITTED) but whose answer a restart lost."""
    job = Job(run_id=run.id, shot_id=shot.id, kind=kind, model=shot.model,
              resolution="480p", seconds=shot.seconds, prompt=shot.prompt, quote=quote,
              state=JobState.SUBMITTED, provider_job_id="fake-lost-in-restart")
    session.add(job)
    session.commit()
    return job


def crash_mid_drafts(service: RunService, session: Session) -> tuple[Run, list[ShotRow]]:
    """Approved, then the process died with every shot marked DRAFTING."""
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    shots = shots_of(session, run.id)
    for shot in shots:
        shot.status = ShotStatus.DRAFTING
    session.commit()
    return run, shots


def crash_mid_finals(service: RunService, session: Session) -> tuple[Run, list[ShotRow]]:
    """All shots approved, full quality started, then the process died on shot 2."""
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    shots = shots_of(session, run.id)
    for shot in shots:
        service.approve_shot(run.id, shot.id)
    service.finalize(run.id)
    shots[0].status = ShotStatus.FINAL_READY
    shots[1].status = ShotStatus.FINALIZING
    session.commit()
    return run, shots


def test_shots_without_a_held_job_go_back_and_drafts_resume(
    service: RunService, session: Session
) -> None:
    run, shots = crash_mid_drafts(service, session)

    passes = service.recover_after_restart()

    assert passes == [PendingRender(run.id, "drafts")]
    assert {shot.status for shot in shots_of(session, run.id)} == {ShotStatus.PENDING}
    service.render_drafts(run.id)
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY


def test_a_shot_whose_job_may_still_charge_fails_and_keeps_its_credits_held(
    service: RunService, session: Session, gate: SpendGate
) -> None:
    run, shots = crash_mid_drafts(service, session)
    # Shots 1 and 3 finished before the crash; shot 2's job was out at the provider.
    shots[0].status = ShotStatus.DRAFT_READY
    shots[2].status = ShotStatus.DRAFT_READY
    session.commit()
    job = held_job(session, run, shots[1], JobKind.DRAFT, quote=192)

    passes = service.recover_after_restart()

    assert passes == []  # nothing left to render: the user decides on the failed shot
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY
    assert [shot.status for shot in shots_of(session, run.id)] == [
        ShotStatus.DRAFT_READY, ShotStatus.FAILED, ShotStatus.DRAFT_READY]
    session.refresh(job)
    assert job.state == JobState.SUBMITTED  # never released: the provider may charge
    assert job.error is not None and "credits held" in job.error
    assert gate.ledger_for(session, run).reserved_total == 192


def test_a_final_without_a_held_job_is_approved_again_and_finals_resume(
    service: RunService, session: Session
) -> None:
    run, shots = crash_mid_finals(service, session)

    passes = service.recover_after_restart()

    assert passes == [PendingRender(run.id, "finals")]
    assert shots_of(session, run.id)[1].status == ShotStatus.APPROVED
    service.render_finals(run.id)
    session.refresh(run)
    assert run.status == RunStatus.FINAL_READY


def test_a_final_whose_outcome_is_unknown_fails_the_run_with_credits_held(
    service: RunService, session: Session, gate: SpendGate
) -> None:
    run, shots = crash_mid_finals(service, session)
    job = held_job(session, run, shots[1], JobKind.FINAL, quote=720)

    passes = service.recover_after_restart()

    assert passes == []
    session.refresh(run)
    assert run.status == RunStatus.FAILED
    assert run.pause_reason is not None and "credits stay held" in run.pause_reason
    assert shots_of(session, run.id)[1].status == ShotStatus.FAILED
    session.refresh(job)
    assert job.state == JobState.SUBMITTED
    assert gate.ledger_for(session, run).reserved_total == 720


def test_runs_that_need_nothing_are_left_alone(service: RunService, session: Session) -> None:
    planned = service.create_run(IDEA, None)
    ready = service.create_run(IDEA, None)
    approve_and_accept(service, ready.id)
    service.render_drafts(ready.id)

    assert service.recover_after_restart() == []
    session.refresh(planned)
    session.refresh(ready)
    assert (planned.status, ready.status) == (RunStatus.PLANNED, RunStatus.DRAFTS_READY)

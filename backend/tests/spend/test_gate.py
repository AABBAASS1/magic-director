"""SpendGate: the only path to VideoProvider.submit. These tests pin the hard cap."""

import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.config import Settings
from app.db import init_db, make_engine
from app.main import create_app
from app.providers.base import JobSpec, JobStatus, ProviderRejected
from app.providers.fake import FakeVideoProvider
from app.runs.models import Job, JobKind, JobState, Run, RunStatus, ShotRow, ShotStatus
from app.spend.gate import (
    BudgetExceeded,
    BudgetFrozen,
    SpendGate,
    UnapprovedRun,
    UnvalidatedPlan,
)

# ltx-2.5 at 480p for 5 s costs 120 credits in the catalog.
JOB_COST = 120


class SpyProvider(FakeVideoProvider):
    """Fake provider that counts submit calls and can be told to raise on submit."""

    def __init__(self, catalog: Catalog, *, submit_error: Exception | None = None) -> None:
        super().__init__(catalog)
        self.submit_calls = 0
        self.submit_error = submit_error

    def submit(self, spec: JobSpec) -> str:
        self.submit_calls += 1
        if self.submit_error is not None:
            raise self.submit_error
        return super().submit(spec)


@pytest.fixture
def catalog() -> Catalog:
    return Catalog.load()


def make_run(
    session: Session, *, budget: int = 500, validated: bool = True, approved: bool = True
) -> tuple[Run, ShotRow]:
    run = Run(
        idea="a cat ad",
        status=RunStatus.DRAFTING if approved else RunStatus.PLANNED,
        budget=budget,
        final_resolution="1080p",
        reroll_rate=0.5,
        reroll_source="assumption",
        plan_validated_at=datetime.now(UTC) if validated else None,
        approved_at=datetime.now(UTC) if approved else None,
    )
    session.add(run)
    session.commit()
    shot = ShotRow(run_id=run.id, index=0, description="cat", prompt="a cat",
                   model="ltx-2.5", seconds=5, status=ShotStatus.PENDING)
    session.add(shot)
    session.commit()
    return run, shot


def make_spec(shot_id: str) -> JobSpec:
    return JobSpec(shot_id=shot_id, kind=JobKind.DRAFT, model="ltx-2.5",
                   resolution="480p", seconds=5, prompt="a cat")


def test_unvalidated_plan_never_reaches_provider(session: Session, catalog: Catalog) -> None:
    provider = SpyProvider(catalog)
    gate = SpendGate(provider)
    run, shot = make_run(session, validated=False)

    with pytest.raises(UnvalidatedPlan):
        gate.submit(session, run, make_spec(shot.id))

    assert provider.submit_calls == 0
    assert session.exec(select(Job)).all() == []


def test_unapproved_run_never_reaches_provider(session: Session, catalog: Catalog) -> None:
    """Defence in depth: a validated plan is not enough, the user must have approved it."""
    provider = SpyProvider(catalog)
    gate = SpendGate(provider)
    run, shot = make_run(session, approved=False)

    with pytest.raises(UnapprovedRun):
        gate.submit(session, run, make_spec(shot.id))

    assert provider.submit_calls == 0
    assert session.exec(select(Job)).all() == []


def test_submit_within_budget_reserves_quote(session: Session, catalog: Catalog) -> None:
    gate = SpendGate(FakeVideoProvider(catalog))
    run, shot = make_run(session, budget=500)

    job = gate.submit(session, run, make_spec(shot.id))

    assert job.state == JobState.SUBMITTED
    assert job.provider_job_id is not None
    assert job.quote == JOB_COST
    assert (job.model, job.resolution, job.seconds, job.prompt) == ("ltx-2.5", "480p", 5, "a cat")
    assert (job.run_id, job.shot_id, job.kind) == (run.id, shot.id, JobKind.DRAFT)
    ledger = gate.ledger_for(session, run)
    assert ledger.reserved_total == JOB_COST
    assert ledger.spent == 0
    assert ledger.available == 500 - JOB_COST


def test_submit_over_budget_raises_and_provider_untouched(
    session: Session, catalog: Catalog
) -> None:
    provider = SpyProvider(catalog)
    gate = SpendGate(provider)
    run, shot = make_run(session, budget=JOB_COST - 1)

    with pytest.raises(BudgetExceeded):
        gate.submit(session, run, make_spec(shot.id))

    assert provider.submit_calls == 0
    assert session.exec(select(Job)).all() == []
    assert gate.ledger_for(session, run).reserved_total == 0


def test_provider_error_releases_reservation(session: Session, catalog: Catalog) -> None:
    gate = SpendGate(SpyProvider(catalog, submit_error=ProviderRejected("invalid prompt")))
    run, shot = make_run(session, budget=500)

    with pytest.raises(ProviderRejected, match="invalid prompt"):
        gate.submit(session, run, make_spec(shot.id))

    job = session.exec(select(Job)).one()
    assert job.state == JobState.FAILED
    assert job.provider_job_id is None
    assert job.error == "invalid prompt"
    assert gate.ledger_for(session, run).reserved_total == 0


def test_ambiguous_provider_error_holds_reservation(session: Session, catalog: Catalog) -> None:
    # A timeout does not tell us whether the provider accepted (and will charge) the job.
    provider = SpyProvider(catalog, submit_error=TimeoutError("read timed out"))
    gate = SpendGate(provider)
    run, shot = make_run(session, budget=JOB_COST + 100)

    with pytest.raises(TimeoutError):
        gate.submit(session, run, make_spec(shot.id))

    job = session.exec(select(Job)).one()
    assert job.state == JobState.SUBMITTING
    assert job.provider_job_id is None
    assert job.error == "submit outcome unknown: read timed out"
    assert gate.ledger_for(session, run).reserved_total == JOB_COST
    # A second job only fits if the first one's credits were released: it must not.
    provider.submit_error = None
    with pytest.raises(BudgetExceeded):
        gate.submit(session, run, make_spec(shot.id))
    assert provider.submit_calls == 1


def test_complete_settles_charge(session: Session, catalog: Catalog, tmp_path: Path) -> None:
    gate = SpendGate(FakeVideoProvider(catalog))
    run, shot = make_run(session, budget=500)
    job = gate.submit(session, run, make_spec(shot.id))

    done = gate.complete(session, job, tmp_path / "media")

    expected_path = tmp_path / "media" / run.id / f"{job.id}.mp4"
    assert done.state == JobState.SUCCEEDED
    assert done.charged == JOB_COST
    assert done.video_path == str(expected_path)
    assert expected_path.is_file()
    ledger = gate.ledger_for(session, run)
    assert (ledger.spent, ledger.reserved_total, ledger.overrun) == (JOB_COST, 0, 0)
    # A job must never be settled twice.
    with pytest.raises(ValueError):
        gate.complete(session, done, tmp_path / "media")


def test_complete_marks_provider_failure_without_charge(
    session: Session, catalog: Catalog, tmp_path: Path
) -> None:
    gate = SpendGate(FakeVideoProvider(catalog, fail_next=1))
    run, shot = make_run(session, budget=500)
    job = gate.submit(session, run, make_spec(shot.id))

    done = gate.complete(session, job, tmp_path / "media")

    assert done.state == JobState.FAILED
    assert done.charged is None
    assert done.error == "fake provider failure"
    ledger = gate.ledger_for(session, run)
    assert (ledger.spent, ledger.reserved_total) == (0, 0)


def test_overcharge_pauses_run(session: Session, catalog: Catalog, tmp_path: Path) -> None:
    gate = SpendGate(FakeVideoProvider(catalog, overcharge_next=30))
    run, shot = make_run(session, budget=2500)
    job = gate.submit(session, run, make_spec(shot.id))

    done = gate.complete(session, job, tmp_path / "media")

    assert done.charged == JOB_COST + 30
    session.refresh(run)
    assert run.overrun == 30
    with pytest.raises(BudgetFrozen):
        gate.submit(session, run, make_spec(shot.id))
    assert gate.ledger_for(session, run).spent == JOB_COST + 30


def test_concurrent_submits_never_exceed_budget(tmp_path: Path, catalog: Catalog) -> None:
    engine: Engine = make_engine(f"sqlite:///{tmp_path / 'concurrent.db'}")
    init_db(engine)
    with Session(engine) as setup:
        run, shot = make_run(setup, budget=500)
        run_id, shot_id = run.id, shot.id

    gate = SpendGate(FakeVideoProvider(catalog))
    start = threading.Barrier(10)
    outcomes: list[str] = []
    outcomes_lock = threading.Lock()

    def worker() -> None:
        # Sessions are not thread-safe, so each thread has its own, and its own Run.
        with Session(engine) as thread_session:
            thread_run = thread_session.get(Run, run_id)
            assert thread_run is not None
            start.wait()
            try:
                gate.submit(thread_session, thread_run, make_spec(shot_id))
                outcome = "ok"
            except BudgetExceeded:
                outcome = "exceeded"
            except Exception as error:  # surfaces anything unexpected in the assert below
                outcome = repr(error)
        with outcomes_lock:
            outcomes.append(outcome)

    threads = [threading.Thread(target=worker) for _ in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(outcomes) == ["exceeded"] * 6 + ["ok"] * 4
    with Session(engine) as check:
        check_run = check.get(Run, run_id)
        assert check_run is not None
        assert gate.ledger_for(check, check_run).reserved_total == 4 * JOB_COST == 480


def test_reconcile_releases_unsubmitted_reservations(session: Session, catalog: Catalog) -> None:
    gate = SpendGate(FakeVideoProvider(catalog))
    run, shot = make_run(session, budget=500)
    submitted = gate.submit(session, run, make_spec(shot.id))
    # A crash between "reserve" and "provider.submit" leaves a RESERVED row with no provider id.
    orphan = Job(run_id=run.id, shot_id=shot.id, kind=JobKind.DRAFT, model="ltx-2.5",
                 resolution="480p", seconds=5, prompt="a cat", quote=JOB_COST,
                 state=JobState.RESERVED)
    session.add(orphan)
    session.commit()
    assert gate.ledger_for(session, run).reserved_total == 2 * JOB_COST

    released = SpendGate.reconcile(session)

    assert released == 1
    session.refresh(orphan)
    assert orphan.state == JobState.FAILED
    assert orphan.error == "released on startup"
    session.refresh(submitted)
    assert submitted.state == JobState.SUBMITTED
    assert gate.ledger_for(session, run).reserved_total == JOB_COST
    # The run can continue: the released credits are available again.
    gate.submit(session, run, make_spec(shot.id))


def test_reconcile_holds_jobs_whose_submit_outcome_is_unknown(
    session: Session, catalog: Catalog
) -> None:
    gate = SpendGate(FakeVideoProvider(catalog))
    run, shot = make_run(session, budget=500)
    # A crash after "mark SUBMITTING" but before "mark SUBMITTED": the provider may have the job.
    in_flight = Job(run_id=run.id, shot_id=shot.id, kind=JobKind.DRAFT, model="ltx-2.5",
                    resolution="480p", seconds=5, prompt="a cat", quote=JOB_COST,
                    state=JobState.SUBMITTING)
    session.add(in_flight)
    session.commit()

    released = SpendGate.reconcile(session)

    assert released == 0
    session.refresh(in_flight)
    assert in_flight.state == JobState.SUBMITTING
    assert in_flight.error == "submit outcome unknown after restart"
    assert gate.ledger_for(session, run).reserved_total == JOB_COST


def test_overrun_from_two_sessions_accumulates(tmp_path: Path, catalog: Catalog) -> None:
    """Session A holds a stale Run while B records an overrun; A's overrun must add to it."""
    engine: Engine = make_engine(f"sqlite:///{tmp_path / 'overrun.db'}")
    init_db(engine)
    provider = FakeVideoProvider(catalog)
    gate = SpendGate(provider)
    with Session(engine) as setup:
        run, shot = make_run(setup, budget=2500)
        job_a_id = gate.submit(setup, run, make_spec(shot.id)).id
        job_b_id = gate.submit(setup, run, make_spec(shot.id)).id
        run_id = run.id

    with Session(engine) as session_a, Session(engine) as session_b:
        job_a = session_a.get(Job, job_a_id)
        stale_run = session_a.get(Run, run_id)  # loaded with overrun 0, stays in A's identity map
        assert job_a is not None and stale_run is not None and stale_run.overrun == 0
        job_b = session_b.get(Job, job_b_id)
        assert job_b is not None

        provider.overcharge_next = 30
        gate.complete(session_b, job_b, tmp_path / "media")
        provider.overcharge_next = 10
        gate.complete(session_a, job_a, tmp_path / "media")

    with Session(engine) as check:
        check_run = check.get(Run, run_id)
        assert check_run is not None
        assert check_run.overrun == 40


class OddPollProvider(FakeVideoProvider):
    """Returns a poll state the gate does not know, to prove it is not treated as success."""

    def poll(self, provider_job_id: str) -> JobStatus:
        return JobStatus(state="cancelled", credits_charged=None, error=None)  # type: ignore[arg-type]


def test_complete_rejects_unknown_poll_state(
    session: Session, catalog: Catalog, tmp_path: Path
) -> None:
    gate = SpendGate(OddPollProvider(catalog))
    run, shot = make_run(session, budget=500)
    job = gate.submit(session, run, make_spec(shot.id))

    with pytest.raises(ValueError, match="cancelled"):
        gate.complete(session, job, tmp_path / "media")

    session.refresh(job)
    assert job.state == JobState.SUBMITTED


def test_create_app_startup_releases_orphan_reservations(settings: Settings) -> None:
    engine = make_engine(settings.database_url)
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    init_db(engine)
    with Session(engine) as setup:
        run, shot = make_run(setup, budget=500)
        orphan = Job(run_id=run.id, shot_id=shot.id, kind=JobKind.DRAFT, model="ltx-2.5",
                     resolution="480p", seconds=5, prompt="a cat", quote=JOB_COST,
                     state=JobState.RESERVED)
        setup.add(orphan)
        setup.commit()
        orphan_id = orphan.id

    create_app(settings)

    with Session(engine) as check:
        loaded = check.get(Job, orphan_id)
        assert loaded is not None
        assert loaded.state == JobState.FAILED
        assert loaded.error == "released on startup"

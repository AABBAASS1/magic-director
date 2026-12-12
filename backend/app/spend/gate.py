"""SpendGate: the only code allowed to call ``VideoProvider.submit``.

Two rules are enforced here, by plain tested code (never by the LLM):

1. No credit is spent for a plan that has not been validated.
2. ``spent + reserved + quote <= budget`` before every submit, even when
   several requests hit the same run at once and across server restarts.

The database is the source of truth. The ledger is rebuilt from the run's Job
rows on every check, so a restart cannot forget a reservation.
"""

import threading
from pathlib import Path

from sqlmodel import Session, col, select

from app.budget.ledger import BudgetExceeded, BudgetFrozen, BudgetLedger
from app.providers.base import JobSpec, VideoProvider
from app.runs.models import Job, JobState, Run

__all__ = ["BudgetExceeded", "BudgetFrozen", "SpendGate", "UnvalidatedPlan"]

# Jobs whose credits are held but not yet charged.
HOLDING_STATES = (JobState.RESERVED, JobState.SUBMITTED)


class UnvalidatedPlan(Exception):
    """The run's plan was never validated, so nothing may be spent on it."""

    def __init__(self, run_id: str) -> None:
        super().__init__(f"Run {run_id} has no validated plan; refusing to spend")
        self.run_id = run_id


class SpendGate:
    """Guards every provider submit with a validated-plan check and the budget cap.

    Locking: each run has its own ``threading.Lock``. The whole
    check-and-reserve (reload run and jobs, quote, reserve, insert the RESERVED
    Job, commit) happens while holding it, so two threads can never both see
    the same free credits. The lock only works inside one process. That is
    enough for v1, which runs one server process for one user on one machine.
    Running several worker processes would need a database-level lock instead.

    One SpendGate instance must be shared by the whole app, otherwise each
    instance would have its own locks and they would not exclude each other.
    """

    def __init__(self, provider: VideoProvider) -> None:
        self._provider = provider
        self._run_locks: dict[str, threading.Lock] = {}
        # Guards _run_locks itself, so two threads cannot create two locks for one run.
        self._run_locks_guard = threading.Lock()

    def _lock_for(self, run_id: str) -> threading.Lock:
        with self._run_locks_guard:
            if run_id not in self._run_locks:
                self._run_locks[run_id] = threading.Lock()
            return self._run_locks[run_id]

    def ledger_for(self, session: Session, run: Run) -> BudgetLedger:
        """Rebuild the run's ledger from the database.

        The run is refreshed first: another session may have changed its
        budget or overrun since this object was loaded.
        """
        session.refresh(run)
        jobs = session.exec(select(Job).where(Job.run_id == run.id)).all()
        reserved = {job.id: job.quote for job in jobs if job.state in HOLDING_STATES}
        spent = sum(job.charged or 0 for job in jobs if job.state == JobState.SUCCEEDED)
        return BudgetLedger(budget=run.budget, spent=spent, reserved=reserved,
                            overrun=run.overrun)

    def submit(self, session: Session, run: Run, spec: JobSpec) -> Job:
        """Reserve the quote, then submit to the provider.

        The Job row is committed as RESERVED before the provider is called, so a
        crash mid-submit leaves a visible reservation that ``reconcile`` frees.
        Raises UnvalidatedPlan, BudgetExceeded or BudgetFrozen without touching
        the provider. A provider error marks the job FAILED (releasing its
        credits) and is re-raised.
        """
        with self._lock_for(run.id):
            ledger = self.ledger_for(session, run)
            if run.plan_validated_at is None:
                raise UnvalidatedPlan(run.id)
            quote = self._provider.quote(spec)
            job = Job(
                run_id=run.id,
                shot_id=spec.shot_id,
                kind=spec.kind,
                model=spec.model,
                resolution=spec.resolution,
                seconds=spec.seconds,
                prompt=spec.prompt,
                quote=quote,
                state=JobState.RESERVED,
            )
            # Raises BudgetExceeded / BudgetFrozen before anything is written.
            ledger.reserve(job.id, quote)
            session.add(job)
            session.commit()

            try:
                provider_job_id = self._provider.submit(spec)
            except Exception as error:
                job.state = JobState.FAILED
                job.error = str(error)
                session.commit()
                raise

            job.provider_job_id = provider_job_id
            job.state = JobState.SUBMITTED
            session.commit()
            session.refresh(job)
            return job

    def complete(self, session: Session, job: Job, media_dir: Path) -> Job:
        """Poll a submitted job and settle it once the provider is done.

        Still queued or running: the job is returned unchanged, poll again later.
        Succeeded: the clip is saved to ``media_dir/<run_id>/<job_id>.mp4`` and
        the charge recorded; a charge above the quote is added to the run's
        overrun, which freezes all further spend on that run.
        Failed: the job is marked FAILED with no charge.
        """
        with self._lock_for(job.run_id):
            # Re-read under the lock so two callers cannot settle the same job twice.
            session.refresh(job)
            if job.state != JobState.SUBMITTED or job.provider_job_id is None:
                raise ValueError(f"Job {job.id} is {job.state.value}, not SUBMITTED")

            status = self._provider.poll(job.provider_job_id)
            if status.state in ("queued", "running"):
                return job

            if status.state == "failed":
                job.state = JobState.FAILED
                job.error = status.error
                session.commit()
                session.refresh(job)
                return job

            dest = media_dir / job.run_id / f"{job.id}.mp4"
            self._provider.fetch(job.provider_job_id, dest)
            # Some providers may not report a charge; then we assume the quote.
            charged = status.credits_charged if status.credits_charged is not None else job.quote
            job.charged = charged
            job.video_path = str(dest)
            job.state = JobState.SUCCEEDED
            if charged > job.quote:
                run = session.get(Run, job.run_id)
                if run is None:
                    raise ValueError(f"Job {job.id} belongs to missing run {job.run_id}")
                run.overrun += charged - job.quote
            session.commit()
            session.refresh(job)
            return job

    @staticmethod
    def reconcile(session: Session) -> int:
        """Free reservations left behind by a crash; return how many.

        A RESERVED job without a provider id was never sent to the provider,
        so it cost nothing and its credits can safely be released. Called once
        at app startup, before any request can submit.
        """
        orphans = session.exec(
            select(Job).where(Job.state == JobState.RESERVED, col(Job.provider_job_id).is_(None))
        ).all()
        for job in orphans:
            job.state = JobState.FAILED
            job.error = "released on startup"
        session.commit()
        return len(orphans)

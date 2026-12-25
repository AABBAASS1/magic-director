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

from sqlmodel import Session, col, select, update

from app.budget.ledger import BudgetExceeded, BudgetFrozen, BudgetLedger
from app.job_kind import IMAGE_KINDS
from app.providers.base import JobSpec, ProviderRejected, VideoProvider
from app.runs.models import Job, JobState, Run, utc_now

__all__ = ["BudgetExceeded", "BudgetFrozen", "SpendGate", "UnapprovedRun", "UnvalidatedPlan"]

# Jobs whose credits are held but not yet charged. SUBMITTING counts too: the
# provider may have accepted the job, so its credits must stay out of reach.
HOLDING_STATES = (JobState.RESERVED, JobState.SUBMITTING, JobState.SUBMITTED)


class UnvalidatedPlan(Exception):
    """The run's plan was never validated, so nothing may be spent on it."""

    def __init__(self, run_id: str) -> None:
        super().__init__(f"Run {run_id} has no validated plan; refusing to spend")
        self.run_id = run_id


class UnapprovedRun(Exception):
    """The user never approved the run's forecast, so nothing may be spent on it.

    Defence in depth: RunService only renders approved runs, but the gate is the last
    line before money moves, so it checks again rather than trusting its caller.
    """

    def __init__(self, run_id: str) -> None:
        super().__init__(f"Run {run_id} was never approved; refusing to spend")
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

    def run_lock(self, run_id: str) -> threading.Lock:
        """The run's spend lock, for other code that changes what the cap check reads.

        RunService.raise_budget holds it while it changes the budget, so a reservation
        is never checked against a budget that is half-way through changing. Never call
        ``submit`` or ``complete`` while holding it: the lock is not re-entrant.
        """
        return self._lock_for(run_id)

    def balance(self) -> int | None:
        """Credits left in the provider account. A free call; None when unknown or unlimited."""
        return self._provider.balance()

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

        The Job row is committed as RESERVED, then as SUBMITTING, before the
        provider is called, so a crash at any point leaves a visible record of
        how far it got (see ``reconcile``).
        Raises UnvalidatedPlan, UnapprovedRun, BudgetExceeded or BudgetFrozen
        without touching the provider. ProviderRejected (the provider surely did not take the
        job) marks it FAILED, releasing its credits. Any other provider error
        (a timeout, say) leaves it SUBMITTING with its credits still reserved,
        because the provider may charge for it. Both are re-raised.
        """
        with self._lock_for(run.id):
            ledger = self.ledger_for(session, run)
            if run.plan_validated_at is None:
                raise UnvalidatedPlan(run.id)
            if run.approved_at is None:
                raise UnapprovedRun(run.id)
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

            # Recorded before the call: from here on the provider might charge us.
            job.state = JobState.SUBMITTING
            session.commit()
            try:
                provider_job_id = self._provider.submit(spec)
            except ProviderRejected as error:
                job.state = JobState.FAILED
                job.error = str(error)
                session.commit()
                raise
            except Exception as error:
                # Outcome unknown: keep the credits reserved (the safe direction).
                job.error = f"submit outcome unknown: {error}"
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
        Succeeded: the clip (a PNG for a still image) is saved to
        ``media_dir/<run_id>/<job_id>.mp4`` and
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

            if status.state != "succeeded":
                # Never settle a charge on a state we do not understand.
                raise ValueError(f"Job {job.id}: unexpected provider state {status.state!r}")

            extension = "png" if job.kind in IMAGE_KINDS else "mp4"
            dest = media_dir / job.run_id / f"{job.id}.{extension}"
            self._provider.fetch(job.provider_job_id, dest)
            # Some providers may not report a charge; then we assume the quote.
            charged = status.credits_charged if status.credits_charged is not None else job.quote
            job.charged = charged
            job.video_path = str(dest)
            job.finished_at = utc_now()
            job.state = JobState.SUCCEEDED
            if charged > job.quote:
                # Add in SQL, not in Python: a Run object this session loaded
                # earlier may be stale, and writing it back would erase an
                # overrun another session recorded in the meantime.
                session.exec(
                    update(Run)
                    .where(col(Run.id) == job.run_id)
                    .values(overrun=col(Run.overrun) + (charged - job.quote))
                )
            session.commit()
            session.refresh(job)
            return job

    @staticmethod
    def reconcile(session: Session) -> int:
        """Clean up jobs a crash left mid-submit; return how many were released.

        Called once at app startup, before any request can submit. Three cases:

        - RESERVED: the provider was never called, so the job cannot cost
          anything. Its credits are released (marked FAILED).
        - SUBMITTING: the provider was called but we never learned the answer.
          It may have accepted the job and will charge for it, so the credits
          stay reserved and the job is flagged for someone to resolve.
        - SUBMITTED: the provider has it and we know its id. Left alone; it is
          settled by ``complete`` as usual.
        """
        never_sent = session.exec(
            select(Job).where(Job.state == JobState.RESERVED, col(Job.provider_job_id).is_(None))
        ).all()
        for job in never_sent:
            job.state = JobState.FAILED
            job.error = "released on startup"

        outcome_unknown = session.exec(select(Job).where(Job.state == JobState.SUBMITTING)).all()
        for job in outcome_unknown:
            if not job.error:
                job.error = "submit outcome unknown after restart"
        session.commit()
        return len(never_sent)

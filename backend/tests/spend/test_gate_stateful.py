"""Money proof at the gate and service level: Hypothesis drives random interleavings of
submit, complete (sometimes overcharged), failed and broken polls, and budget raises,
and checks the cap after every single step.

Invariants, after every step:
- not frozen: spent + reserved <= budget (the hard cap);
- frozen: spent + reserved <= budget + overrun (only the provider's own overcharges can
  push past the cap, never a submit of ours);
- once frozen, nothing new reaches the provider and committed credits (spent + reserved
  - overrun) never grow: only jobs already in flight can still settle.

Uses the fake provider with a tiny fetch, so no paid API and no ffmpeg.
"""

import shutil
import tempfile
from contextlib import suppress
from datetime import UTC, datetime
from pathlib import Path

from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule
from sqlmodel import Session, select

from app.budget.ledger import BudgetExceeded, BudgetFrozen
from app.catalog.catalog import Catalog
from app.config import Settings
from app.db import init_db, make_engine
from app.job_kind import ANCHOR_SHOT_ID
from app.planning.fake import FakePlanner
from app.providers.base import JobSpec, JobStatus
from app.providers.fake import FakeVideoProvider
from app.runs.models import Job, JobKind, JobState, Run, RunStatus, ShotRow, ShotStatus
from app.runs.service import InvalidSettings, InvalidState, RunService
from app.spend.gate import SpendGate

CATALOG = Catalog.load()
# (model, resolution) at 4 s: quotes 96, 288, 192 and 720 credits.
SPECS = [("ltx-2.5", "480p"), ("ltx-2.5", "1080p"), ("wan-3.0", "480p"), ("wan-3.0", "1080p")]


class ScriptedProvider(FakeVideoProvider):
    """The fake provider, plus a poll that can break and a fetch that writes 4 bytes."""

    def __init__(self) -> None:
        super().__init__(CATALOG)
        self.submit_calls = 0
        self.break_next_poll = False

    def submit(self, spec: JobSpec) -> str:
        self.submit_calls += 1
        return super().submit(spec)

    def poll(self, provider_job_id: str) -> JobStatus:
        if self.break_next_poll:
            self.break_next_poll = False
            raise ConnectionError("poll dropped")  # outcome unknown: credits stay held
        return super().poll(provider_job_id)

    def fetch(self, provider_job_id: str, dest: Path) -> Path:
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(b"clip")
        return dest


class GateMachine(RuleBasedStateMachine):
    def __init__(self) -> None:
        super().__init__()
        self.folder = Path(tempfile.mkdtemp())
        engine = make_engine(f"sqlite:///{self.folder / 'money.db'}")
        init_db(engine)
        self.session = Session(engine)
        self.media = self.folder / "media"
        self.provider = ScriptedProvider()
        self.gate = SpendGate(self.provider)
        self.service = RunService(
            self.session, FakePlanner(), CATALOG, self.gate,
            Settings(database_url=f"sqlite:///{self.folder / 'money.db'}", media_dir=self.media,
                     look_takes=1, shot_previews=False),
        )
        now = datetime.now(UTC)
        self.run = Run(idea="money proof", status=RunStatus.DRAFTING, budget=1000,
                       final_resolution="1080p", reroll_rate=0.5, reroll_source="assumption",
                       plan_validated_at=now, approved_at=now)
        self.session.add(self.run)
        self.session.commit()
        self.shot = ShotRow(run_id=self.run.id, index=0, description="d", prompt="p",
                            model="ltx-2.5", seconds=4, status=ShotStatus.DRAFTING)
        self.session.add(self.shot)
        self.session.commit()
        # Set when the ledger first freezes: the submit count and committed credits then.
        self.frozen_at: tuple[int, int] | None = None

    def teardown(self) -> None:
        self.session.close()
        shutil.rmtree(self.folder, ignore_errors=True)

    def submitted_jobs(self) -> list[Job]:
        return list(self.session.exec(
            select(Job).where(Job.run_id == self.run.id, Job.state == JobState.SUBMITTED)
            .order_by(Job.created_at)  # type: ignore[arg-type]
        ).all())

    # ---- steps ---------------------------------------------------------------------

    @rule(which=st.sampled_from(SPECS))
    def submit(self, which: tuple[str, str]) -> None:
        model, resolution = which
        spec = JobSpec(shot_id=self.shot.id, kind=JobKind.DRAFT, model=model,
                       resolution=resolution, seconds=4, prompt="p")
        with suppress(BudgetExceeded, BudgetFrozen):  # refused by the cap: nothing sent
            self.gate.submit(self.session, self.run, spec)

    @rule()
    def submit_anchor(self) -> None:
        """The anchor image is a job like any other: it must fit under the same cap."""
        spec = JobSpec(shot_id=ANCHOR_SHOT_ID, kind=JobKind.ANCHOR, model="z-image-turbo",
                       resolution="640px", seconds=0, prompt="anchor", aspect="9:16")
        with suppress(BudgetExceeded, BudgetFrozen):
            self.gate.submit(self.session, self.run, spec)

    @precondition(lambda self: bool(self.submitted_jobs()))
    @rule(pick=st.integers(min_value=0, max_value=20),
          overcharge=st.sampled_from([0, 0, 0, 1, 50]))
    def complete(self, pick: int, overcharge: int) -> None:
        jobs = self.submitted_jobs()
        self.provider.overcharge_next = overcharge
        self.gate.complete(self.session, jobs[pick % len(jobs)], self.media)
        self.provider.overcharge_next = 0

    @precondition(lambda self: bool(self.submitted_jobs()))
    @rule(pick=st.integers(min_value=0, max_value=20))
    def failed_poll(self, pick: int) -> None:
        jobs = self.submitted_jobs()
        self.provider.fail_next = 1
        self.gate.complete(self.session, jobs[pick % len(jobs)], self.media)

    @precondition(lambda self: bool(self.submitted_jobs()))
    @rule(pick=st.integers(min_value=0, max_value=20))
    def broken_poll(self, pick: int) -> None:
        jobs = self.submitted_jobs()
        self.provider.break_next_poll = True
        try:
            self.gate.complete(self.session, jobs[pick % len(jobs)], self.media)
        except ConnectionError:
            self.session.rollback()

    @rule(step=st.integers(min_value=-200, max_value=1500))
    def raise_budget(self, step: int) -> None:
        self.session.refresh(self.run)
        # Not higher, or frozen: refused, and nothing changes.
        with suppress(InvalidSettings, InvalidState):
            self.service.raise_budget(self.run.id, self.run.budget + step, confirm=True)

    # ---- the proof -----------------------------------------------------------------

    @invariant()
    def never_over_the_cap(self) -> None:
        ledger = self.gate.ledger_for(self.session, self.run)
        committed = ledger.spent + ledger.reserved_total
        if not ledger.frozen:
            assert committed <= ledger.budget
            return
        assert committed <= ledger.budget + ledger.overrun
        honest = committed - ledger.overrun
        if self.frozen_at is None:
            self.frozen_at = (self.provider.submit_calls, honest)
        calls_then, honest_then = self.frozen_at
        assert self.provider.submit_calls == calls_then  # nothing new was sent
        assert honest <= honest_then  # only in-flight jobs settle or free up


    @invariant()
    def never_over_the_cap_by_the_rows(self) -> None:
        """The same cap, summed straight from the Job rows, not through the gate's ledger.

        The gate's own ledger is the code under test, so a gate that forgot to hold some
        job state would fool never_over_the_cap. Counting rows independently catches that.
        """
        self.session.expire_all()
        run = self.session.get(Run, self.run.id)
        assert run is not None
        jobs = self.session.exec(select(Job).where(Job.run_id == run.id)).all()
        spent = sum(job.charged or 0 for job in jobs if job.state == JobState.SUCCEEDED)
        held = sum(
            job.quote
            for job in jobs
            if job.state in (JobState.RESERVED, JobState.SUBMITTING, JobState.SUBMITTED)
        )
        assert spent + held <= run.budget + run.overrun


GateMachine.TestCase.settings = settings(max_examples=60, stateful_step_count=30,
                                         deadline=None)
test_gate_money_proof = GateMachine.TestCase

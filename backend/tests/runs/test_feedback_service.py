"""Per-shot feedback in RunService: concurrency, locks, planner failure, money.

No test calls the network; the planner is FakePlanner or a small subclass of it.
"""

import threading

import pytest
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.checks.brief_check import FakeBriefChecker, check_factory
from app.config import Settings
from app.llm.validated import LlmFailed
from app.planning.fake import FakePlanner
from app.planning.schema import Brief, RewriteResult, Shot
from app.runs.models import Job, LlmCall, PromptChange, RunStatus, ShotRow, ShotStatus
from app.runs.service import InvalidState, PlannerUnavailable, RunService
from app.spend.gate import SpendGate
from tests.runs.helpers import approve_and_accept

IDEA = "A 30-second ad for a reusable water bottle"


class SpyRewrite(FakePlanner):
    """Records the run id of each rewrite and can poke the database or fail mid-call."""

    def __init__(self, engine: Engine | None = None, fail: bool = False) -> None:
        self.run_ids: list[str | None] = []
        self.engine = engine
        self.fail = fail
        self.could_write: list[bool] = []

    def rewrite_shot(
        self, brief: Brief, shot: Shot, feedback: str, *, run_id: str | None = None
    ) -> RewriteResult:
        self.run_ids.append(run_id)
        if self.engine is not None:
            # The real planner logs an LlmCall on its own session mid-call. A writer with a
            # short busy timeout only gets the lock if the caller holds no write transaction.
            with self.engine.connect() as conn:
                conn.exec_driver_sql("PRAGMA busy_timeout = 100")
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                conn.exec_driver_sql("ROLLBACK")
            self.could_write.append(True)
        if self.fail:
            raise LlmFailed("rewrite", "model down")
        return super().rewrite_shot(brief, shot, feedback, run_id=run_id)


def build(session: Session, catalog: Catalog, gate: SpendGate, settings: Settings,
          planner: FakePlanner, flag: bool = True) -> RunService:
    return RunService(
        session, planner, catalog, gate, settings,
        check_factory=check_factory(lambda _id: FakeBriefChecker()) if flag else None,
    )


def drafts_ready(service: RunService) -> str:
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    return run.id


def shot_rows(session: Session, run_id: str) -> list[ShotRow]:
    session.expire_all()
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all()
    return sorted(rows, key=lambda s: s.index)


def jobs(session: Session, run_id: str) -> list[Job]:
    session.expire_all()
    return list(session.exec(select(Job).where(Job.run_id == run_id)).all())


def test_two_concurrent_confirms_buy_one_reroll(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    planner = SpyRewrite()
    service = build(session, catalog, gate, settings, planner, flag=False)
    run_id = drafts_ready(service)
    shot = shot_rows(session, run_id)[2]
    change = service.propose_feedback(run_id, shot.id, "bigger")
    before = len(jobs(session, run_id))
    # Plain values only: the worker threads must never touch the outer test session's ORM objects.
    shot_id, change_id, quote = shot.id, change.id, change.quote
    engine = session.get_bind()
    barrier = threading.Barrier(2)
    outcomes: list[str] = []

    def attempt() -> None:
        with Session(engine) as own:
            other = RunService(own, planner, catalog, gate, settings)
            barrier.wait()
            try:
                result = other.confirm_feedback(run_id, shot_id, change_id, quote)
                outcomes.append("changed" if result.changed else "unchanged")
            except InvalidState:
                outcomes.append("conflict")

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(outcomes) == ["changed", "conflict"]

    session.expire_all()  # the scheduled pass runs on a fresh session in the app
    service.render_drafts(run_id)  # the pass the winning request schedules
    service.render_drafts(run_id)  # a duplicate pass buys nothing
    assert len(jobs(session, run_id)) == before + 1


def test_approving_a_shot_cancels_its_open_proposal(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    service = build(session, catalog, gate, settings, SpyRewrite(), flag=False)
    run_id = drafts_ready(service)
    shot = shot_rows(session, run_id)[2]
    change = service.propose_feedback(run_id, shot.id, "bigger")
    before = len(jobs(session, run_id))

    service.approve_shot(run_id, shot.id)

    session.expire_all()
    assert session.get(PromptChange, change.id).status == "cancelled"  # type: ignore[union-attr]
    with pytest.raises(InvalidState):
        service.confirm_feedback(run_id, shot.id, change.id, change.quote)
    assert shot_rows(session, run_id)[2].status == ShotStatus.APPROVED
    assert len(jobs(session, run_id)) == before


def test_confirm_applies_through_the_reject_path_with_the_new_prompt(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    service = build(session, catalog, gate, settings, SpyRewrite(), flag=False)
    run_id = drafts_ready(service)
    shot = shot_rows(session, run_id)[2]
    change = service.propose_feedback(run_id, shot.id, "  bigger  ")
    assert change.feedback == "bigger"

    result = service.confirm_feedback(run_id, shot.id, change.id, change.quote)

    assert result.changed and result.run.status == RunStatus.DRAFTING
    assert shot_rows(session, run_id)[2].status == ShotStatus.REJECTED
    service.render_drafts(run_id)
    rerolled = max(jobs(session, run_id), key=lambda j: j.created_at)
    assert rerolled.prompt == change.new_prompt and rerolled.quote == change.quote


def test_rewrite_runs_with_no_write_lock_and_tied_to_the_run(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    planner = SpyRewrite(engine=session.get_bind())  # type: ignore[arg-type]
    service = build(session, catalog, gate, settings, planner)
    run_id = drafts_ready(service)  # the flagged shot's check proposal rewrote once already
    assert planner.could_write == [True]
    shot = shot_rows(session, run_id)[2]

    service.propose_feedback(run_id, shot.id, "bigger")  # the user's proposal

    assert planner.could_write == [True, True]
    assert planner.run_ids == [run_id, run_id]


def test_failed_rewrite_for_a_flag_creates_no_proposal_and_never_blocks(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    planner = SpyRewrite(fail=True)
    service = build(session, catalog, gate, settings, planner)

    run_id = drafts_ready(service)

    assert planner.run_ids == [run_id]  # it did try
    assert session.exec(select(PromptChange)).all() == []
    session.expire_all()
    assert service.get_run(run_id).status == RunStatus.DRAFTS_READY


def test_a_crashing_rewrite_for_a_flag_never_blocks(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    class Crashes(SpyRewrite):
        def rewrite_shot(self, brief: Brief, shot: Shot, feedback: str, *,
                         run_id: str | None = None) -> RewriteResult:
            raise RuntimeError("boom")

    service = build(session, catalog, gate, settings, Crashes())
    run_id = drafts_ready(service)
    assert service.get_run(run_id).status == RunStatus.DRAFTS_READY
    assert session.exec(select(PromptChange)).all() == []


def test_failed_rewrite_for_the_user_is_a_readable_502_and_changes_nothing(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    service = build(session, catalog, gate, settings, SpyRewrite(fail=True), flag=False)
    run_id = drafts_ready(service)
    shot = shot_rows(session, run_id)[2]

    with pytest.raises(PlannerUnavailable):
        service.propose_feedback(run_id, shot.id, "bigger")

    assert session.exec(select(PromptChange)).all() == []


def test_feedback_refused_when_the_shot_is_rendering(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    planner = SpyRewrite()
    service = build(session, catalog, gate, settings, planner, flag=False)
    run_id = drafts_ready(service)
    shot = shot_rows(session, run_id)[2]
    shot.status = ShotStatus.DRAFTING
    session.commit()

    with pytest.raises(InvalidState):
        service.propose_feedback(run_id, shot.id, "bigger")

    assert planner.run_ids == []  # refused before any LLM call


def test_a_proposal_for_a_shot_that_changed_during_the_rewrite_is_refused(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    """The slow LLM call holds no lock, so the shot can be approved meanwhile."""
    engine = session.get_bind()

    class ApprovesDuringRewrite(SpyRewrite):
        def rewrite_shot(self, brief: Brief, shot: Shot, feedback: str, *,
                         run_id: str | None = None) -> RewriteResult:
            with Session(engine) as other:  # type: ignore[arg-type]
                row = other.exec(select(ShotRow).where(
                    ShotRow.run_id == run_id, ShotRow.index == shot.index)).one()
                row.status = ShotStatus.APPROVED
                other.commit()
            return super().rewrite_shot(brief, shot, feedback, run_id=run_id)

    service = build(session, catalog, gate, settings, ApprovesDuringRewrite(), flag=False)
    run_id = drafts_ready(service)
    shot = shot_rows(session, run_id)[2]

    with pytest.raises(InvalidState):
        service.propose_feedback(run_id, shot.id, "bigger")

    assert session.exec(select(PromptChange)).all() == []


def test_the_rewrite_cost_is_logged_in_dollars_not_credits(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    service = build(session, catalog, gate, settings, SpyRewrite(), flag=False)
    run_id = drafts_ready(service)
    before = len(jobs(session, run_id))
    service.propose_feedback(run_id, shot_rows(session, run_id)[2].id, "bigger")
    assert len(jobs(session, run_id)) == before
    assert all(call.cost_usd >= 0 for call in session.exec(select(LlmCall)).all())


def test_init_db_adds_the_prompt_change_table_to_an_old_database(session: Session) -> None:
    from sqlalchemy import inspect, text

    from app.db import init_db

    engine = session.get_bind()
    session.close()
    with engine.begin() as conn:  # type: ignore[union-attr]
        conn.execute(text("DROP TABLE promptchange"))
    init_db(engine)  # type: ignore[arg-type]
    assert inspect(engine).has_table("promptchange")

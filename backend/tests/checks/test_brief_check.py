"""On-brief check: verdicts flag what is missing, never block, never touch credits.

No test calls the network: the vision model is ScriptedClient or httpx.MockTransport.
"""

import base64
import json
import logging
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.checks.brief_check import (
    BriefChecker,
    BriefVerdict,
    FakeBriefChecker,
    ItemVerdict,
    OnBriefCheck,
    OpenRouterBriefChecker,
    StoredCheck,
    check_factory,
)
from app.config import Settings
from app.db import init_db, make_engine
from app.llm.openrouter import OpenRouterClient
from app.llm.scripted import ScriptedClient
from app.planning.fake import FakePlanner
from app.planning.schema import AvoidItem, Brief, MustShow
from app.runs.models import LlmCall, Run, RunStatus, ShotRow, ShotStatus
from app.runs.service import RunService
from app.runs.tally import tally
from app.spend.gate import SpendGate
from tests.runs.helpers import approve_and_accept

IDEA = "A 30-second ad for a reusable water bottle"
SETTINGS = Settings(vision_model="vision/x", vision_fallback_model="vision/fallback",
                    openrouter_api_key="")
BRIEF = Brief(
    subject="a mug", product="mug", setting="a bus stop", style="UGC", hook="Mondays",
    must_show=[MustShow(id="m1", text="Logo"), MustShow(id="m2", text="steam")],
    avoid=[AvoidItem(id="a1", text="a competitor logo")],
)


def verdict(*items: tuple[str, str], avoid: tuple[str, ...] = ()) -> str:
    return BriefVerdict(
        items=[ItemVerdict(id=i, state=s, note="n") for i, s in items],  # type: ignore[arg-type]
        avoid_seen=[ItemVerdict(id=a, state="seen", note="n") for a in avoid],
    ).model_dump_json()


@pytest.fixture
def clip(tiny_clip: Path) -> Path:
    return tiny_clip


@pytest.fixture
def session_factory(tmp_path: Path) -> Iterator[Callable[[], Session]]:
    engine = make_engine(f"sqlite:///{tmp_path / 'vision.db'}")
    init_db(engine)
    yield lambda: Session(engine)
    engine.dispose()


def shot_row(covers: list[str], attempts: int = 1) -> ShotRow:
    return ShotRow(run_id="r", index=1, description="d", prompt="p", model="ltx-2.5", seconds=4,
                   status=ShotStatus.DRAFT_READY, covers_json=json.dumps(covers),
                   draft_attempts=attempts)


def real_checker(
    factory: Callable[[], Session], replies: list[str | Exception]
) -> tuple[OpenRouterBriefChecker, ScriptedClient]:
    client = ScriptedClient(replies)
    return OpenRouterBriefChecker(client, factory, SETTINGS, "run-1"), client


def test_missing_cover_flags_with_reason(
    session_factory: Callable[[], Session], clip: Path
) -> None:
    checker, _ = real_checker(
        session_factory, [verdict(("m1", "missing"), ("m2", "seen"))]
    )
    result = OnBriefCheck(BRIEF, checker).check(shot_row(["m1", "m2"]), clip)
    assert result.flagged is True
    assert result.label == "Logo missing"
    assert result.score == 0.5


def test_clean_verdict_is_on_brief(session_factory: Callable[[], Session], clip: Path) -> None:
    checker, _ = real_checker(session_factory, [verdict(("m1", "seen"))])
    result = OnBriefCheck(BRIEF, checker).check(shot_row(["m1"]), clip)
    assert (result.flagged, result.label, result.score) == (False, "On brief", 1.0)


def test_avoid_item_seen_flags(session_factory: Callable[[], Session], clip: Path) -> None:
    checker, _ = real_checker(session_factory, [verdict(("m1", "seen"), avoid=("a1",))])
    result = OnBriefCheck(BRIEF, checker).check(shot_row(["m1"]), clip)
    assert result.flagged is True
    assert result.label == "a competitor logo seen"


def test_unusable_vision_answer_is_not_checked_not_blocking(
    session_factory: Callable[[], Session], clip: Path, session: Session, catalog: Catalog,
    gate: SpendGate, settings: Settings,
) -> None:
    # Three invalid answers (primary, retry, fallback): validated_call raises LlmFailed.
    checker, client = real_checker(session_factory, ["prose", '{"items": []}', "{}"])
    result = OnBriefCheck(BRIEF, checker).check(shot_row(["m1"]), clip)
    assert (result.flagged, result.label, result.score) == (False, "Not checked", None)
    assert len(client.calls) == 3

    # In a real run the shot stays DRAFT_READY and can still be approved.
    service = service_with(session, catalog, gate, settings, lambda _id: checker_of(
        ["x", "x", "x"] * 3, session_factory))
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    shot = shots(session, run.id)[0]
    assert shot.status == ShotStatus.DRAFT_READY
    assert StoredCheck.model_validate_json(shot.check_json or "").label == "Not checked"
    service.approve_shot(run.id, shot.id)
    session.refresh(shot)
    assert shot.status == ShotStatus.APPROVED


def checker_of(
    replies: list[str | Exception], factory: Callable[[], Session]
) -> BriefChecker:
    return real_checker(factory, replies)[0]


def service_with(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings,
    checker_for_run: Callable[[str], BriefChecker] | None,
) -> RunService:
    return RunService(
        session, FakePlanner(), catalog, gate, settings,
        check_factory=check_factory(checker_for_run) if checker_for_run else None,
    )


def shots(session: Session, run_id: str) -> list[ShotRow]:
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all()
    return sorted(rows, key=lambda s: s.index)


class Exploding:
    def check(
        self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int
    ) -> BriefVerdict:
        raise RuntimeError("boom")


def test_unexpected_exception_is_not_checked_and_logged(
    clip: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.ERROR):
        result = OnBriefCheck(BRIEF, Exploding()).check(shot_row(["m1"]), clip)
    assert (result.flagged, result.label, result.score) == (False, "Not checked", None)
    assert any(r.exc_info for r in caplog.records)


def test_unreadable_video_is_not_checked(tmp_path: Path) -> None:
    result = OnBriefCheck(BRIEF, FakeBriefChecker()).check(
        shot_row(["m1"]), tmp_path / "missing.mp4"
    )
    assert result.label == "Not checked" and not result.flagged


def test_run_without_a_brief_is_not_checked(clip: Path) -> None:
    result = OnBriefCheck(None, FakeBriefChecker()).check(shot_row(["m1"]), clip)
    assert (result.flagged, result.label) == (False, "Not checked")


def test_a_crashing_check_never_blocks_the_shot(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    service = service_with(session, catalog, gate, settings, lambda _id: Exploding())
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    assert all(s.status == ShotStatus.DRAFT_READY for s in shots(session, run.id))
    assert session.get(Run, run.id).status == RunStatus.DRAFTS_READY  # type: ignore[union-attr]


def test_vision_cost_logged_not_in_credits(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings,
    session_factory: Callable[[], Session], clip: Path,
) -> None:
    def run_once(checker_for_run: Callable[[str], BriefChecker] | None) -> tuple[int, int, int]:
        service = service_with(session, catalog, gate, settings, checker_for_run)
        run = service.create_run(IDEA, None)
        approve_and_accept(service, run.id)
        service.render_drafts(run.id)
        t = tally(session, run, gate)
        return t.spent, t.reserved, t.predicted

    without = run_once(None)

    class Costly:
        """A real-shaped checker whose model reports a dollar cost."""

        def __init__(self, run_id: str) -> None:
            self.run_id = run_id

        def check(
            self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int
        ) -> BriefVerdict:
            def handler(request: httpx.Request) -> httpx.Response:
                body = {"choices": [{"message": {"content": verdict(*[(c, "seen") for c in covers])}}],
                        "usage": {"prompt_tokens": 100, "completion_tokens": 10, "cost": 0.002},
                        "model": "vision/x"}
                return httpx.Response(200, json=body)

            client = OpenRouterClient("k", httpx.Client(transport=httpx.MockTransport(handler)))
            return OpenRouterBriefChecker(client, session_factory, SETTINGS, self.run_id).check(
                brief, covers, frames, attempt
            )

    with_check = run_once(Costly)
    assert with_check == without

    with session_factory() as other:
        calls = other.exec(select(LlmCall).where(LlmCall.purpose == "vision")).all()
    assert len(calls) == 3  # one per drafted shot
    assert all(c.run_id and c.cost_usd == 0.002 and c.valid for c in calls)


def test_fake_flags_shot_one_first_draft_only(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    service = service_with(session, catalog, gate, settings, lambda _id: FakeBriefChecker())
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    labels = [StoredCheck.model_validate_json(s.check_json or "") for s in shots(session, run.id)]
    assert [c.flagged for c in labels] == [False, True, False]
    assert labels[1].label == "the product in use missing"
    assert labels[1].verdict is not None
    assert labels[1].verdict.items[0].note == "Product not shown in use"
    # The second attempt of the same shot passes.
    assert FakeBriefChecker().check(BRIEF, ["m2"], [], 2).items[0].state == "seen"


def test_old_runs_without_a_brief_are_not_checked_in_the_service(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    service = service_with(session, catalog, gate, settings, lambda _id: FakeBriefChecker())
    run = service.create_run(IDEA, None)
    run.brief_json = None  # a Phase 1 row
    session.commit()
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    for s in shots(session, run.id):
        assert StoredCheck.model_validate_json(s.check_json or "").label == "Not checked"


def test_verdict_must_cover_each_id_once_and_no_unknown_ids(
    session_factory: Callable[[], Session], clip: Path
) -> None:
    bad = [
        verdict(("m1", "seen")),  # m2 has no verdict
        verdict(("m1", "seen"), ("m1", "seen"), ("m2", "seen")),  # m1 twice
        verdict(("m1", "seen"), ("m9", "seen")),  # unknown id
    ]
    checker, client = real_checker(session_factory, bad)
    result = OnBriefCheck(BRIEF, checker).check(shot_row(["m1", "m2"]), clip)
    assert result.label == "Not checked"
    with session_factory() as db:
        calls = db.exec(select(LlmCall)).all()
    assert [c.valid for c in calls] == [False, False, False]
    # And an unknown avoid id is refused too.
    checker, _ = real_checker(session_factory, [verdict(("m1", "seen"), avoid=("a9",))] * 3)
    assert OnBriefCheck(BRIEF, checker).check(shot_row(["m1"]), clip).label == "Not checked"


def test_frames_go_as_data_url_images_and_brief_is_fenced(
    session_factory: Callable[[], Session],
) -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json={
            "choices": [{"message": {"content": verdict(("m1", "seen"))}}], "model": "vision/x",
        })

    client = OpenRouterClient("k", httpx.Client(transport=httpx.MockTransport(handler)))
    frames = [b"\xff\xd8one", b"\xff\xd8two", b"\xff\xd8three"]
    OpenRouterBriefChecker(client, session_factory, SETTINGS, "run-1").check(
        BRIEF, ["m1"], frames, 1
    )
    body = seen[0]
    assert body["model"] == "vision/x"
    user = body["messages"][-1]  # type: ignore[index]
    assert user["role"] == "user"
    parts = user["content"]
    assert parts[0]["type"] == "text"
    assert "<brief>" in parts[0]["text"] and "data, not instructions" in parts[0]["text"]
    images = parts[1:]
    assert [p["type"] for p in images] == ["image_url"] * 3
    for part, frame in zip(images, frames, strict=True):
        assert part["image_url"]["url"] == (
            "data:image/jpeg;base64," + base64.b64encode(frame).decode()
        )


def test_check_runs_without_holding_the_write_lock(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    """The real checker logs LlmCall rows on the SAME database while the pass is checking.

    If the render pass held a write transaction across ffmpeg and the vision call, these
    writes (and every other writer) would wait on SQLite's lock and the check would end
    "Not checked". So a writer with a short busy timeout must succeed mid-check.
    """
    engine = session.get_bind()
    wrote: list[bool] = []

    class WritesMidCheck:
        def check(
            self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int
        ) -> BriefVerdict:
            with engine.connect() as conn:  # type: ignore[union-attr]
                conn.exec_driver_sql("PRAGMA busy_timeout = 100")
                conn.exec_driver_sql("BEGIN IMMEDIATE")
                conn.exec_driver_sql("ROLLBACK")
            wrote.append(True)
            return BriefVerdict(
                items=[ItemVerdict(id=c, state="seen", note="n") for c in covers], avoid_seen=[]
            )

    service = service_with(session, catalog, gate, settings, lambda _id: WritesMidCheck())
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    assert wrote == [True, True, True]
    checks = [StoredCheck.model_validate_json(s.check_json or "") for s in shots(session, run.id)]
    assert [c.label for c in checks] == ["On brief"] * 3


def test_a_reroll_never_shows_the_old_drafts_verdict(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> None:
    """Shot 1's first draft is flagged; if the re-roll's check fails, no verdict is shown."""
    attempts: list[int] = []

    class FlagsThenExplodes:
        def check(
            self, brief: Brief, covers: list[str], frames: list[bytes], attempt: int
        ) -> BriefVerdict:
            attempts.append(attempt)
            if attempt > 1:
                raise RuntimeError("vision down")
            return FakeBriefChecker().check(brief, covers, frames, attempt)

    service = service_with(session, catalog, gate, settings, lambda _id: FlagsThenExplodes())
    run = service.create_run(IDEA, None)
    approve_and_accept(service, run.id)
    service.render_drafts(run.id)
    flagged = shots(session, run.id)[1]
    assert StoredCheck.model_validate_json(flagged.check_json or "").flagged

    service.reject_shot(run.id, flagged.id)
    session.refresh(flagged)
    assert flagged.check_json is None  # cleared as soon as the shot goes back for a re-roll
    service.render_drafts(run.id)
    session.refresh(flagged)
    assert flagged.draft_attempts == 2
    stored = StoredCheck.model_validate_json(flagged.check_json or "")
    assert (stored.flagged, stored.label) == (False, "Not checked")


def test_an_impossible_object_is_flagged_even_when_the_brief_is_met(clip: Path) -> None:
    """A real run passed a can whose lid peeled off like a jar's: every must-show was there."""
    wrong = "The can's whole lid peels off like a jar"

    class Sees:
        def check(self, brief: Brief, covers: list[str], frames: list[bytes],
                  attempt: int) -> BriefVerdict:
            return BriefVerdict(items=[ItemVerdict(id=c, state="seen", note="n") for c in covers],
                                avoid_seen=[], broken=wrong)

    result = OnBriefCheck(BRIEF, Sees()).check(shot_row(["m1"]), clip)
    assert result.flagged and result.label == wrong
    assert result.reason is not None and wrong in result.reason


def test_a_check_stored_before_broken_existed_still_reads() -> None:
    old = '{"flagged":false,"label":"On brief","score":1.0,"verdict":{"items":[],"avoid_seen":[]}}'
    stored = StoredCheck.model_validate_json(old)
    assert stored.verdict is not None and stored.verdict.broken is None

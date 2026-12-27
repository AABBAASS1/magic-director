"""Three photos of the main shot, then a picture of every shot, then video (spec F14, F17,
F18), with the settings a new user gets."""

import threading
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.config import Settings
from app.forecast.forecast import Forecast
from app.main import create_app
from app.planning.fake import FakePlanner
from app.planning.schema import BriefResult
from app.providers.base import ProviderRejected
from app.providers.fake import FakeVideoProvider
from app.runs.models import Job, JobKind, JobState, LlmCall, Run, RunStatus, ShotRow, utc_now
from app.runs.service import InvalidState, RunService
from app.runs.tally import tally
from app.spend.gate import SpendGate
from tests.anchor.test_anchor import PNG
from tests.runs.helpers import approve_as_shown

IDEA = "A 15-second ad for a cold brew can"
A, S, D, F = JobKind.ANCHOR, JobKind.STILL, JobKind.DRAFT, JobKind.FINAL


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(database_url=f"sqlite:///{tmp_path / 't.db'}", media_dir=tmp_path / "media",
                    poll_interval=0)


@pytest.fixture
def service(
    session: Session, catalog: Catalog, gate: SpendGate, settings: Settings
) -> RunService:
    return RunService(session, FakePlanner(), catalog, gate, settings)


def bought(provider: FakeVideoProvider) -> list[JobKind]:
    return [spec.kind for spec in provider.submitted_specs]


def forecast_of(run: Run) -> Forecast:
    assert run.forecast_json is not None
    return Forecast.model_validate_json(run.forecast_json)


def shots_of(session: Session, run: Run) -> list[ShotRow]:
    rows = session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all()
    return sorted(rows, key=lambda shot: shot.index)


def to_looks(service: RunService) -> Run:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    service.session.refresh(run)
    return run


def to_previews(service: RunService) -> Run:
    run = to_looks(service)
    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    service.session.refresh(run)
    return run


# ---- price ---------------------------------------------------------------------------


def test_every_picture_is_in_the_price_before_approval(service: RunService) -> None:
    run = service.create_run(IDEA, None)
    priced = forecast_of(run)
    assert (priced.anchor, priced.takes, priced.stills) == (15, 3, 15)
    assert priced.total == 15 + 15 + priced.drafts + priced.rerolls + priced.finals
    assert priced.saved == priced.baseline - priced.total
    assert priced.anchor_formula == "first photos = 3 × 5 = 15"
    assert priced.stills_formula == "shot pictures = 3 shots × 5 = 15"
    assert f"15 + 15 + {priced.drafts:,}" in priced.total_formula


def test_the_users_own_photo_replaces_the_three(service: RunService) -> None:
    run = service.create_run(IDEA, None)
    priced = forecast_of(service.use_uploaded_anchor(run.id, PNG))
    assert (priced.anchor, priced.stills) == (0, 15)


# ---- nothing is bought before the user says so ---------------------------------------


def test_stops_at_three_photos_then_at_the_shot_pictures(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = to_looks(service)
    assert run.status == RunStatus.ANCHOR_READY
    assert bought(provider) == [A, A, A]
    assert len({spec.prompt for spec in provider.submitted_specs}) == 3
    service.render_drafts(run.id)  # a stray pass buys nothing
    assert bought(provider) == [A, A, A]

    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    service.render_drafts(run.id)
    session.refresh(run)
    assert run.status == RunStatus.PREVIEWS_READY
    assert bought(provider) == [A, A, A, S, S, S]
    assert tally(session, run, service.gate).spent == 30

    assert service.accept_previews(run.id).changed is True
    assert service.accept_previews(run.id).changed is False
    service.render_drafts(run.id)
    assert set(bought(provider)[6:]) <= {D, F} and len(bought(provider)) == 9


def test_the_picked_photo_is_what_the_shots_are_built_from(
    service: RunService, provider: FakeVideoProvider
) -> None:
    run = to_looks(service)
    takes = service.run_view(run).takes
    assert len(takes) == 3
    service.accept_anchor(run.id, takes[2].id)
    service.render_drafts(run.id)
    stills = [spec for spec in provider.submitted_specs if spec.kind == S]
    assert {spec.image_path for spec in stills} == {takes[2].video_path}


def test_a_photo_from_elsewhere_cannot_be_picked(service: RunService) -> None:
    run = to_looks(service)
    with pytest.raises(InvalidState):
        service.accept_anchor(run.id, "not-a-take")
    assert service.get_run(run.id).status == RunStatus.ANCHOR_READY


def test_make_another_keeps_the_first_three(
    service: RunService, provider: FakeVideoProvider
) -> None:
    run = to_looks(service)
    service.regenerate_anchor(run.id)
    service.render_drafts(run.id)
    view = service.run_view(run)
    assert len(view.takes) == 4 and bought(provider) == [A] * 4
    assert run.anchor_path == view.takes[-1].video_path  # the new one starts chosen


def test_each_clip_starts_from_its_own_picture(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = to_previews(service)
    pictures = {row.row.id: row.still_path for row in service.run_view(run).shots}
    assert len(set(pictures.values())) == 3
    service.accept_previews(run.id)
    service.render_drafts(run.id)
    for shot in shots_of(session, run):
        service.approve_shot(run.id, shot.id)
    service.finalize(run.id)
    service.render_finals(run.id)
    session.refresh(run)
    assert run.status == RunStatus.FINAL_READY
    clips = [spec for spec in provider.submitted_specs if spec.kind in (D, F)]
    assert {(spec.shot_id, spec.image_path) for spec in clips} == set(pictures.items())
    after = tally(session, run, service.gate)
    assert after.baseline_actual is not None
    assert after.baseline_actual - after.spent == after.saved


# ---- trouble -------------------------------------------------------------------------


def test_two_photos_are_enough_when_one_fails(
    service: RunService, provider: FakeVideoProvider
) -> None:
    provider.fail_next = 1
    run = to_looks(service)
    assert run.status == RunStatus.ANCHOR_READY
    assert len(service.run_view(run).takes) == 2


def test_a_failed_shot_picture_costs_nothing_and_the_shot_uses_the_look(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = to_looks(service)
    service.accept_anchor(run.id)
    provider.fail_next = 1
    service.render_drafts(run.id)
    session.refresh(run)
    first = shots_of(session, run)[0]
    assert run.status == RunStatus.PREVIEWS_READY
    assert service.run_view(run).shots[0].still_path is None
    assert tally(session, run, service.gate).spent == 25
    service.accept_previews(run.id)
    service.render_drafts(run.id)
    clip = next(s for s in provider.submitted_specs if s.shot_id == first.id and s.kind in (D, F))
    assert clip.image_path == run.anchor_path


def test_redo_buys_one_picture_and_keeps_the_old_one_if_it_fails(
    service: RunService, session: Session, provider: FakeVideoProvider
) -> None:
    run = to_previews(service)
    shot = shots_of(session, run)[1]
    before = service.run_view(run).shots[1].still_path
    provider.fail_next = 1
    service.redo_still(run.id, shot.id)
    service.render_drafts(run.id)
    assert service.run_view(run).shots[1].still_path == before
    service.redo_still(run.id, shot.id)
    service.render_drafts(run.id)
    session.refresh(run)
    assert service.run_view(run).shots[1].still_path != before
    assert run.status == RunStatus.PREVIEWS_READY
    assert bought(provider) == [A] * 3 + [S] * 5
    service.accept_previews(run.id)
    with pytest.raises(InvalidState):
        service.redo_still(run.id, shot.id)


@pytest.mark.parametrize("budget, made", [(12, [A, A]), (22, [A, A, A, S])])
def test_the_cap_holds_between_pictures_and_a_raise_carries_on(
    service: RunService, session: Session, provider: FakeVideoProvider,
    budget: int, made: list[JobKind],
) -> None:
    run = service.create_run(IDEA, None)
    service.update_plan_settings(run.id, budget, None)
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    session.refresh(run)
    if run.status == RunStatus.ANCHOR_READY:
        service.accept_anchor(run.id)
        service.render_drafts(run.id)
        session.refresh(run)
    assert run.status == RunStatus.PAUSED_BUDGET
    assert bought(provider) == made
    assert tally(session, run, service.gate).spent <= budget

    service.raise_budget(run.id, 100, confirm=True)
    service.render_drafts(run.id)
    session.refresh(run)
    wanted = [A] * 3 if S not in made else [A] * 3 + [S] * 3
    assert bought(provider) == wanted  # nothing twice


def test_a_restart_between_photos_finishes_the_three(
    service: RunService, session: Session, provider: FakeVideoProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = service.create_run(IDEA, None)
    approve_as_shown(service, run.id)
    real = provider.submit

    def crash_on_the_second(spec):  # type: ignore[no-untyped-def]
        if len(provider.submitted_specs) == 1:
            raise SystemExit  # the process dies
        return real(spec)

    monkeypatch.setattr(provider, "submit", crash_on_the_second)
    with pytest.raises(SystemExit):
        service.render_drafts(run.id)
    session.rollback()
    monkeypatch.setattr(provider, "submit", real)
    SpendGate.reconcile(session)
    assert [p.run_id for p in service.recover_after_restart()] == [run.id]
    service.render_drafts(run.id)
    session.refresh(run)
    assert run.status == RunStatus.ANCHOR_READY
    # The second one may have been charged, so it is not bought again.
    assert bought(provider) == [A, A]
    assert tally(session, run, service.gate).reserved == 5


def test_every_photo_refused_stops_the_run_unspent(
    service: RunService, session: Session, provider: FakeVideoProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(spec):  # type: ignore[no-untyped-def]
        raise ProviderRejected("no")

    monkeypatch.setattr(provider, "submit", refuse)
    run = to_looks(service)
    assert run.status == RunStatus.FAILED
    assert tally(session, run, service.gate).spent == 0


def test_a_plan_priced_before_this_keeps_its_price_and_its_flow(
    service: RunService, session: Session, provider: FakeVideoProvider, settings: Settings
) -> None:
    service.settings = settings.model_copy(update={"look_takes": 1, "shot_previews": False})
    run = service.create_run(IDEA, None)
    service.settings = settings
    approve_as_shown(service, run.id)
    service.render_drafts(run.id)
    assert bought(provider) == [A]
    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    session.refresh(run)
    assert run.status == RunStatus.DRAFTS_READY and S not in bought(provider)


# ---- progress ------------------------------------------------------------------------


def test_progress_counts_what_is_finished(
    service: RunService, session: Session, provider: FakeVideoProvider,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[tuple[int, int]] = []
    run = service.create_run(IDEA, None)
    assert service.run_view(run).progress is None
    approve_as_shown(service, run.id)
    real = service._wait_for

    def look(job: Job) -> Job:
        now = service.run_view(service.get_run(run.id)).progress
        assert now is not None and now.percent < 100
        seen.append((now.done, now.total))
        return real(job)

    monkeypatch.setattr(service, "_wait_for", look)
    service.render_drafts(run.id)
    service.accept_anchor(run.id)
    service.render_drafts(run.id)
    service.accept_previews(run.id)
    service.render_drafts(run.id)
    assert seen == [(0, 3), (1, 3), (2, 3)] * 3
    assert service.run_view(run).progress is None


def test_progress_learns_how_long_jobs_take_here(service: RunService, session: Session) -> None:
    run = to_looks(service)
    for job in session.exec(select(Job).where(Job.state == JobState.SUCCEEDED)).all():
        assert job.finished_at is not None
        job.finished_at = job.created_at + timedelta(seconds=40)
    session.commit()
    assert service._usual_job(A) == 40
    assert service._usual_job(S) == 20  # still the built-in guess
    assert run.status == RunStatus.ANCHOR_READY


def test_planning_percent_follows_the_planners_answers(
    service: RunService, session: Session
) -> None:
    started = utc_now()
    at = [service.planning_percent("x", started)]
    for purpose in ("route", "brief", "plan"):
        session.add(LlmCall(run_id="x", purpose=purpose, model="m", valid=True, seconds=10))
        session.commit()
        at.append(service.planning_percent("x", utc_now()))
    assert at[0] < 3 and at[1] < at[2] < at[3] == 99


# ---- over HTTP -----------------------------------------------------------------------


@pytest.fixture
def app(settings: Settings, provider: FakeVideoProvider) -> FastAPI:
    application = create_app(settings)
    application.state.gate = SpendGate(provider)
    return application


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


def test_the_whole_flow_over_http(client: TestClient) -> None:
    run = client.post("/api/runs", json={"idea": IDEA}).json()
    url = f"/api/runs/{run['id']}"
    client.post(f"{url}/approve", json={
        "budget": run["budget"], "forecast_total": run["forecast"]["total"]})
    run = client.get(url).json()
    assert run["status"] == "ANCHOR_READY" and run["progress"] is None
    assert [client.get(take["url"]).status_code for take in run["takes"]] == [200] * 3
    pictures = {client.get(take["url"]).content for take in run["takes"]}
    assert len(pictures) == 3  # the demo's three really differ

    client.post(f"{url}/anchor/accept", json={"take_id": run["takes"][1]["id"]})
    run = client.get(url).json()
    assert run["status"] == "PREVIEWS_READY"
    assert run["anchor_url"] == run["takes"][1]["url"]
    assert all(client.get(shot["still_url"]).status_code == 200 for shot in run["shots"])
    client.post(f"{url}/shots/{run['shots'][0]['id']}/still")
    assert client.get(url).json()["status"] == "PREVIEWS_READY"
    client.post(f"{url}/previews/accept")
    run = client.get(url).json()
    assert run["status"] == "DRAFTS_READY"
    assert run["tally"]["spent"] >= 35


def test_planning_can_be_asked_about_only_while_it_runs(app: FastAPI, client: TestClient) -> None:
    run_id = "a" * 32
    inside, go = threading.Event(), threading.Event()

    class Slow(FakePlanner):
        def brief(self, idea: str, *, run_id: str | None = None) -> BriefResult:
            inside.set()
            go.wait(10)
            return super().brief(idea, run_id=run_id)

    app.state.planner = Slow()
    answers = []
    sender = threading.Thread(
        target=lambda: answers.append(client.post("/api/runs", json={"idea": IDEA, "id": run_id})))
    sender.start()
    assert inside.wait(10)
    assert 0 <= client.get(f"/api/runs/{run_id}/planning").json()["percent"] < 100
    assert client.post("/api/runs", json={"idea": IDEA, "id": run_id}).status_code == 409
    go.set()
    sender.join()
    assert answers[0].json()["id"] == run_id
    assert client.get(f"/api/runs/{run_id}/planning").status_code == 404
    assert client.post("/api/runs", json={"idea": IDEA, "id": run_id}).status_code == 409
    assert client.post("/api/runs", json={"idea": IDEA, "id": "../x"}).status_code == 422

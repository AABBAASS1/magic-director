"""The brief lives on the run, stays editable until approval, and re-plans on every edit."""

import sqlite3
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.config import Settings
from app.db import init_db, make_engine
from app.llm.scripted import ScriptedClient
from app.llm.validated import LlmFailed
from app.main import create_app
from app.planning.fake import FakePlanner
from app.planning.openrouter import OpenRouterPlanner
from app.planning.schema import Brief, PlanResult
from app.providers.fake import FakeVideoProvider
from app.runs.models import Job, LlmCall, Run, RunStatus, ShotRow
from app.runs.service import FAILED_PLANNER_REASON, InvalidState, RunService
from app.spend.gate import SpendGate
from tests.api.test_runs_api import approve_run, make_run, wait_for_drafts

Json = dict[str, Any]
IDEA = "A 30-second ad for a reusable bottle"


class CinematicPlanner(FakePlanner):
    """A planner whose price depends on the brief: a cinematic style uses the pricier model."""

    def plan(
        self, idea: str, brief: Brief, preset: str | None, *, run_id: str | None = None
    ) -> PlanResult:
        result = super().plan(idea, brief, preset, run_id=run_id)
        if "cinematic" in brief.style:
            for shot in result.plan.shots:
                shot.model = "wan-3.0"
        return result


def edited(brief: Json, **changes: Any) -> Json:
    return {**brief, **changes}


def test_create_run_stores_brief(client: TestClient, app: FastAPI) -> None:
    body = make_run(client)
    assert body["brief"]["must_show"][0]["id"] == "m1"
    assert body["brief"]["subject"].startswith("A 30-second ad")
    assert [shot["covers"] for shot in body["shots"]] == [["m1"], ["m2"], ["m1"]]
    with Session(app.state.engine) as session:
        run = session.get(Run, body["id"])
        assert run is not None and run.brief_json is not None
        assert Brief.model_validate_json(run.brief_json).hook == body["brief"]["hook"]
        rows = session.exec(select(ShotRow).where(ShotRow.run_id == run.id)).all()
        assert sorted(r.covers_json for r in rows) == ['["m1"]', '["m1"]', '["m2"]']


def test_coming_soon_run_has_no_brief(client: TestClient) -> None:
    body = make_run(client, "A two hour documentary about bridges")
    assert body["status"] == "COMING_SOON"
    assert body["brief"] is None


def test_phase_one_numbers_still_hold(client: TestClient) -> None:
    forecast = make_run(client)["forecast"]
    assert (forecast["total"], forecast["baseline"], forecast["saved"]) == (1877, 1949, 72)


def test_edit_brief_replans_and_reprices(app: FastAPI, client: TestClient) -> None:
    app.state.planner = CinematicPlanner()
    run = make_run(client)
    before = run["forecast"]["total"]
    response = client.put(
        f"/api/runs/{run['id']}/brief", json=edited(run["brief"], style="cinematic, anamorphic")
    )
    assert response.status_code == 200
    body = response.json()
    assert body["brief"]["style"] == "cinematic, anamorphic"
    assert {shot["model"] for shot in body["shots"]} == {"wan-3.0"}
    assert body["forecast"]["total"] != before
    assert len(body["shots"]) == 3  # replaced, not appended
    with Session(app.state.engine) as session:
        assert len(session.exec(select(ShotRow).where(ShotRow.run_id == run["id"])).all()) == 3


def test_edit_brief_with_new_must_show_is_covered(client: TestClient) -> None:
    run = make_run(client)
    items = [{"id": f"m{i}", "text": f"thing {i}"} for i in (1, 2, 3, 4)]
    body = client.put(f"/api/runs/{run['id']}/brief", json=edited(run["brief"], must_show=items)).json()
    covered = {c for shot in body["shots"] for c in shot["covers"]}
    assert covered == {"m1", "m2", "m3", "m4"}


def test_edit_brief_invalidates_old_approval_numbers(client: TestClient, app: FastAPI) -> None:
    app.state.planner = CinematicPlanner()
    run = make_run(client)
    old = {"budget": run["budget"], "forecast_total": run["forecast"]["total"]}
    client.put(f"/api/runs/{run['id']}/brief", json=edited(run["brief"], style="cinematic"))
    assert client.post(f"/api/runs/{run['id']}/approve", json=old).status_code == 409


def test_edit_brief_resets_approved_at(client: TestClient, app: FastAPI) -> None:
    run = make_run(client)
    with Session(app.state.engine) as session:
        row = session.get(Run, run["id"])
        assert row is not None
        row.approved_at = row.created_at  # simulate a stale value on a PLANNED run
        session.commit()
    client.put(f"/api/runs/{run['id']}/brief", json=run["brief"])
    with Session(app.state.engine) as session:
        row = session.get(Run, run["id"])
        assert row is not None and row.approved_at is None


def test_brief_edit_after_approval_conflicts(client: TestClient) -> None:
    run = make_run(client)
    assert approve_run(client, run["id"]).status_code == 202
    wait_for_drafts(client, run["id"])
    before = client.get(f"/api/runs/{run['id']}").json()
    response = client.put(
        f"/api/runs/{run['id']}/brief", json=edited(run["brief"], hook="A different hook")
    )
    assert response.status_code == 409
    assert client.get(f"/api/runs/{run['id']}").json()["brief"] == before["brief"]
    assert client.get(f"/api/runs/{run['id']}").json()["shots"] == before["shots"]


def test_edit_brief_race_with_approve_loses_cleanly(client: TestClient, app: FastAPI) -> None:
    """The service reads PLANNED, then the run is approved: the compare-and-set refuses."""
    run = make_run(client)
    with Session(app.state.engine) as session:
        service = RunService(session, app.state.planner, app.state.catalog, app.state.gate,
                             app.state.settings)
        real_plan = app.state.planner.plan

        def approve_then_plan(*args: Any, **kwargs: Any) -> PlanResult:
            with Session(app.state.engine) as other:
                row = other.get(Run, run["id"])
                assert row is not None
                row.status = RunStatus.DRAFTING
                other.commit()
            result: PlanResult = real_plan(*args, **kwargs)
            return result

        app.state.planner.plan = approve_then_plan
        service.planner = app.state.planner
        with pytest.raises(InvalidState, match="PLANNED"):
            service.edit_brief(run["id"], Brief.model_validate(edited(run["brief"], hook="Late")))
    with Session(app.state.engine) as session:
        row = session.get(Run, run["id"])
        assert row is not None and row.brief_json is not None
        assert Brief.model_validate_json(row.brief_json).hook == run["brief"]["hook"]


def _snapshot(app: FastAPI, run_id: str) -> tuple[Any, ...]:
    with Session(app.state.engine) as session:
        row = session.get(Run, run_id)
        assert row is not None
        shots = session.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all()
        return (row.status, row.brief_json, row.plan_json, row.forecast_json, row.budget,
                row.final_resolution, sorted((s.id, s.prompt, s.model) for s in shots))


@pytest.mark.parametrize("changes", [{"budget": 3000}, {"final_resolution": "720p"}])
def test_edit_brief_refuses_when_settings_change_during_replan(
    app: FastAPI, client: TestClient, changes: Json
) -> None:
    """A PATCH /plan landing while the planner thinks must not be priced over with stale settings."""
    run = make_run(client)
    real_plan = app.state.planner.plan

    def patch_settings_then_plan(*args: Any, **kwargs: Any) -> PlanResult:
        with Session(app.state.engine) as other:
            RunService(other, app.state.planner, app.state.catalog, app.state.gate,
                       app.state.settings).update_plan_settings(
                run["id"], changes.get("budget"), changes.get("final_resolution"))
        result: PlanResult = real_plan(*args, **kwargs)
        return result

    app.state.planner.plan = patch_settings_then_plan
    with Session(app.state.engine) as session:
        service = RunService(session, app.state.planner, app.state.catalog, app.state.gate,
                             app.state.settings)
        with pytest.raises(InvalidState):
            service.edit_brief(run["id"], Brief.model_validate(edited(run["brief"], hook="Late")))
    app.state.planner.plan = real_plan
    after = _snapshot(app, run["id"])
    with Session(app.state.engine) as session:
        row = session.get(Run, run["id"])
        assert row is not None and row.brief_json is not None
        assert Brief.model_validate_json(row.brief_json).hook == run["brief"]["hook"]
        # Only the PATCH's own write is there: the forecast is the PATCH's, not the edit's.
        assert row.budget == changes.get("budget", run["budget"])
    assert after[0] == RunStatus.PLANNED


def test_edit_brief_replan_failure_over_http_is_502_and_changes_nothing(
    app: FastAPI, client: TestClient, settings: Settings
) -> None:
    run = make_run(client)
    before = _snapshot(app, run["id"])

    class FailsToPlan(FakePlanner):
        def plan(
            self, idea: str, brief: Brief, preset: str | None, *, run_id: str | None = None
        ) -> PlanResult:
            raise LlmFailed("plan", "garbage")

    app.state.planner = FailsToPlan()
    response = client.put(f"/api/runs/{run['id']}/brief", json=edited(run["brief"], hook="New"))
    assert response.status_code == 502
    assert _snapshot(app, run["id"]) == before
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "PLANNED"


def test_edit_brief_replan_failure_through_openrouter_planner_is_502(
    app: FastAPI, client: TestClient, settings: Settings
) -> None:
    run = make_run(client)
    before = _snapshot(app, run["id"])
    bad = ScriptedClient(['{"nope": 1}', "not json", '{"still": "wrong"}'])
    engine = app.state.engine
    app.state.planner = OpenRouterPlanner(bad, lambda: Session(engine), settings)
    response = client.put(f"/api/runs/{run['id']}/brief", json=edited(run["brief"], hook="New"))
    assert response.status_code == 502
    assert _snapshot(app, run["id"]) == before


def test_failed_run_cannot_be_approved_into_spending(app: FastAPI, client: TestClient) -> None:
    class Broken(FakePlanner):
        def brief(self, idea: str, *, run_id: str | None = None) -> Any:
            raise LlmFailed("brief", "garbage")

    app.state.planner = Broken()
    run = make_run(client)
    assert run["status"] == "FAILED"
    approve_run(client, run["id"])  # status code deliberately not pinned here
    body = client.get(f"/api/runs/{run['id']}").json()
    assert body["status"] == "FAILED"
    with Session(app.state.engine) as session:
        assert session.exec(select(Job)).all() == []
        row = session.get(Run, run["id"])
        assert row is not None
        assert app.state.gate.ledger_for(session, row).spent == 0


def test_brief_needs_one_must_show(client: TestClient) -> None:
    run = make_run(client)
    response = client.put(f"/api/runs/{run['id']}/brief", json=edited(run["brief"], must_show=[]))
    assert response.status_code == 422
    assert client.get(f"/api/runs/{run['id']}").json()["brief"] == run["brief"]


def test_brief_edit_unknown_run_is_404(client: TestClient) -> None:
    run = make_run(client)
    assert client.put("/api/runs/nope/brief", json=run["brief"]).status_code == 404


def test_planner_failure_fails_run_with_zero_credits(session: Session, settings: Settings) -> None:
    route = '{"recipe": "shorts_ugc", "suggestion": null}'
    client = ScriptedClient([route, '{"nope": 1}', "not json", '{"still": "wrong"}'])
    engine = session.get_bind()
    planner = OpenRouterPlanner(client, lambda: Session(engine), settings)
    catalog = Catalog.load()
    service = RunService(session, planner, catalog, SpendGate(FakeVideoProvider(catalog)), settings)
    run = service.create_run(IDEA, None)
    assert run.status == RunStatus.FAILED
    assert run.pause_reason is not None
    assert run.pause_reason.startswith(FAILED_PLANNER_REASON + ". ")
    assert "didn't fit the plan" in run.pause_reason  # says why, in words
    assert run.plan_json is None and run.brief_json is None
    assert session.exec(select(Job)).all() == []
    assert session.exec(select(ShotRow)).all() == []
    calls = session.exec(select(LlmCall)).all()
    assert [c.purpose for c in calls] == ["route", "brief", "brief", "brief"]
    assert {c.run_id for c in calls} == {run.id}  # every attempt is tied to the run
    assert service.gate.ledger_for(session, run).spent == 0


def test_planner_failure_over_http_is_a_failed_run(app: FastAPI, client: TestClient) -> None:
    class Broken(FakePlanner):
        def brief(self, idea: str, *, run_id: str | None = None) -> Any:
            raise LlmFailed("brief", "garbage")

    app.state.planner = Broken()
    body = make_run(client)
    assert body["status"] == "FAILED"
    assert body["brief"] is None
    assert body["tally"] is None


def test_successful_llm_calls_are_tied_to_run(session: Session, settings: Settings) -> None:
    fake = FakePlanner()
    brief = fake.brief(IDEA).brief
    plan = fake.plan(IDEA, brief, None).plan
    client = ScriptedClient(
        ['{"recipe": "shorts_ugc", "suggestion": null}', brief.model_dump_json(),
         plan.model_dump_json()]
    )
    engine = session.get_bind()
    planner = OpenRouterPlanner(client, lambda: Session(engine), settings)
    catalog = Catalog.load()
    service = RunService(session, planner, catalog, SpendGate(FakeVideoProvider(catalog)), settings)
    run = service.create_run(IDEA, None)
    assert run.status == RunStatus.PLANNED
    calls = session.exec(select(LlmCall)).all()
    assert [c.purpose for c in calls] == ["route", "brief", "plan"]
    assert {c.run_id for c in calls} == {run.id}


# ---- main.py wiring ------------------------------------------------------------------


def test_empty_key_uses_fake_planner(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'a.db'}",
                              media_dir=tmp_path / "m", openrouter_api_key="   "))
    assert isinstance(app.state.planner, FakePlanner)


def test_key_uses_openrouter_planner(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'b.db'}",
                              media_dir=tmp_path / "m", openrouter_api_key=" sk-test "))
    assert isinstance(app.state.planner, OpenRouterPlanner)


# ---- existing databases ---------------------------------------------------------------


def test_init_db_adds_new_columns_to_an_existing_database(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    engine = make_engine(f"sqlite:///{path}")
    init_db(engine)
    with Session(engine) as session:
        run = Run(idea="old", status=RunStatus.PLANNED, budget=100, final_resolution="1080p",
                  reroll_rate=0.5, reroll_source="default")
        session.add(run)
        session.add(ShotRow(run_id=run.id, index=0, description="d", prompt="p", model="ltx-2.5",
                            seconds=4, status="PENDING"))  # type: ignore[arg-type]
        session.commit()
    engine.dispose()
    # Turn it into a Phase 1 database: the two new columns do not exist.
    with sqlite3.connect(path) as raw:
        raw.execute("ALTER TABLE run DROP COLUMN brief_json")
        raw.execute("ALTER TABLE shotrow DROP COLUMN covers_json")

    engine = make_engine(f"sqlite:///{path}")
    init_db(engine)
    init_db(engine)  # idempotent
    with Session(engine) as session:
        run = session.exec(select(Run)).one()
        shot = session.exec(select(ShotRow)).one()
        assert run.brief_json is None
        assert shot.covers_json == "[]"


def test_openrouter_http_client_is_closed_on_shutdown(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'c.db'}",
                              media_dir=tmp_path / "m", openrouter_api_key="sk-test"))
    http_client = app.state.http_client
    assert not http_client.is_closed
    with TestClient(app):
        assert not http_client.is_closed
    assert http_client.is_closed


def test_no_http_client_without_a_key(tmp_path: Path) -> None:
    app = create_app(Settings(database_url=f"sqlite:///{tmp_path / 'd.db'}",
                              media_dir=tmp_path / "m", openrouter_api_key=""))
    assert app.state.http_client is None
    with TestClient(app):
        pass

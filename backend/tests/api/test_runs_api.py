"""HTTP API tests: validation, error mapping and the full demo flow."""

import time
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.config import Settings
from app.main import create_app
from app.runs.models import Run
from tests.api.conftest import SpyPlanner

Json = dict[str, Any]


def make_run(client: TestClient, idea: str = "A 30-second ad for a reusable bottle") -> Json:
    response = client.post("/api/runs", json={"idea": idea})
    assert response.status_code == 201
    body: Json = response.json()
    return body


def wait_for_status(client: TestClient, run_id: str, status: str) -> Json:
    """Poll GET until the run reaches `status` (TestClient usually needs one poll)."""
    body: Json = {}
    for _ in range(100):
        body = client.get(f"/api/runs/{run_id}").json()
        if body["status"] == status:
            return body
        time.sleep(0.1)
    raise AssertionError(f"run never reached {status}; last status {body.get('status')}")


def run_count(app: FastAPI) -> int:
    with Session(app.state.engine) as session:
        return len(session.exec(select(Run)).all())


@pytest.mark.parametrize("idea", ["", "   ", "x" * 4001])
def test_idea_validation(
    client: TestClient, app: FastAPI, planner: SpyPlanner, idea: str
) -> None:
    response = client.post("/api/runs", json={"idea": idea})

    assert response.status_code == 422
    assert planner.route_calls == 0
    assert planner.plan_calls == 0
    assert run_count(app) == 0


def test_idea_is_stripped_and_4000_chars_are_allowed(client: TestClient) -> None:
    body = make_run(client, "  " + "x" * 4000 + "  ")

    assert body["idea"] == "x" * 4000


@pytest.mark.parametrize("budget", [0, -5, 12.5, "abc", "12"])
def test_budget_validation(client: TestClient, budget: object) -> None:
    run = make_run(client)

    response = client.patch(f"/api/runs/{run['id']}/plan", json={"budget": budget})

    assert response.status_code == 422
    assert client.get(f"/api/runs/{run['id']}").json()["budget"] == 2500


def test_budget_below_committed_credits_is_422_with_message(client: TestClient) -> None:
    run = make_run(client)
    client.post(f"/api/runs/{run['id']}/approve")
    wait_for_status(client, run["id"], "DRAFTS_READY")  # drafts are now charged

    response = client.post(
        f"/api/runs/{run['id']}/budget", json={"budget": 10, "confirm": True}
    )

    assert response.status_code == 422
    assert "budget" in response.json()["detail"].lower()
    assert client.get(f"/api/runs/{run['id']}").json()["budget"] == 2500


def test_plan_budget_below_one_is_rejected_and_valid_edit_reforecasts(client: TestClient) -> None:
    run = make_run(client)

    response = client.patch(
        f"/api/runs/{run['id']}/plan", json={"budget": 3000, "final_resolution": "720p"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["budget"] == 3000
    assert body["final_resolution"] == "720p"
    assert body["forecast"]["final_resolution"] == "720p"


def test_unsupported_resolution_is_422(client: TestClient) -> None:
    run = make_run(client)

    response = client.patch(f"/api/runs/{run['id']}/plan", json={"final_resolution": "4k"})

    assert response.status_code == 422


def test_raise_budget_without_confirm_is_422(client: TestClient) -> None:
    run = make_run(client)
    client.post(f"/api/runs/{run['id']}/approve")
    wait_for_status(client, run["id"], "DRAFTS_READY")

    response = client.post(
        f"/api/runs/{run['id']}/budget", json={"budget": 5000, "confirm": False}
    )

    assert response.status_code == 422


def test_coming_soon_flow(client: TestClient) -> None:
    run = make_run(client, "A feature film about a lighthouse keeper")

    assert run["status"] == "COMING_SOON"
    assert run["coming_soon_suggestion"]
    assert run["forecast"] is None
    assert run["tally"] is None
    assert run["shots"] == []
    assert client.post(f"/api/runs/{run['id']}/approve").status_code == 409


def test_create_run_returns_plan_forecast_and_tally(client: TestClient) -> None:
    body = make_run(client)

    assert body["status"] == "PLANNED"
    assert body["budget"] == 2500
    assert body["demo_mode"] is True
    assert body["forecast"]["total"] == 1872
    assert body["tally"]["basis"] == "estimate"
    assert [shot["policy"] for shot in body["shots"]] == ["direct", "draft", "direct"]
    assert body["shots"][0]["model_reason"]
    assert body["shots"][0]["draft_url"] is None
    assert body["pause"] is None
    assert body["video_url"] is None


def test_end_to_end_demo_download(client: TestClient) -> None:
    run = make_run(client)
    run_id = run["id"]

    approve = client.post(f"/api/runs/{run_id}/approve")
    assert approve.status_code == 202
    drafts = wait_for_status(client, run_id, "DRAFTS_READY")

    for shot in drafts["shots"]:
        assert shot["draft_url"] is not None
        assert client.get(shot["draft_url"]).status_code == 200  # served by the static mount
        shot_approve = client.post(f"/api/runs/{run_id}/shots/{shot['id']}/approve")
        assert shot_approve.status_code == 200

    finalize = client.post(f"/api/runs/{run_id}/finalize")
    assert finalize.status_code == 202
    final = wait_for_status(client, run_id, "FINAL_READY")

    assert final["video_url"] == f"/api/runs/{run_id}/video"
    assert final["tally"]["basis"] == "actual"
    assert final["tally"]["spent"] <= final["budget"]
    video = client.get(final["video_url"])
    assert video.status_code == 200
    assert video.headers["content-type"] == "video/mp4"
    assert video.headers["content-disposition"] == (
        f'attachment; filename="imagine-engine-{run_id[:8]}.mp4"'
    )
    assert len(video.content) > 0
    assert video.content[4:8] == b"ftyp"  # a real MP4 container, not placeholder bytes


def test_reject_rerenders_the_shot(client: TestClient) -> None:
    run = make_run(client)
    client.post(f"/api/runs/{run['id']}/approve")
    drafts = wait_for_status(client, run["id"], "DRAFTS_READY")
    drafted = drafts["shots"][1]  # the only shot that drafts

    response = client.post(f"/api/runs/{run['id']}/shots/{drafted['id']}/reject")

    assert response.status_code == 202
    again = wait_for_status(client, run["id"], "DRAFTS_READY")
    assert again["shots"][1]["draft_attempts"] == 2


def test_wrong_state_returns_409(client: TestClient) -> None:
    run = make_run(client)

    response = client.post(f"/api/runs/{run['id']}/finalize")

    assert response.status_code == 409
    assert "DRAFTS_READY" in response.json()["detail"]


def test_plan_edit_after_approval_returns_409(client: TestClient) -> None:
    run = make_run(client)
    client.post(f"/api/runs/{run['id']}/approve")

    response = client.patch(f"/api/runs/{run['id']}/plan", json={"budget": 3000})

    assert response.status_code == 409


def test_video_before_final_is_409(client: TestClient) -> None:
    run = make_run(client)

    response = client.get(f"/api/runs/{run['id']}/video")

    assert response.status_code == 409
    assert "FINAL_READY" in response.json()["detail"]


def test_unknown_run_404(client: TestClient) -> None:
    for method, path in [
        ("get", "/api/runs/nope"),
        ("patch", "/api/runs/nope/plan"),
        ("post", "/api/runs/nope/approve"),
        ("post", "/api/runs/nope/shots/x/approve"),
        ("post", "/api/runs/nope/shots/x/reject"),
        ("post", "/api/runs/nope/finalize"),
        ("get", "/api/runs/nope/video"),
    ]:
        kwargs: Json = {"json": {}} if method == "patch" else {}
        assert client.request(method, path, **kwargs).status_code == 404, path
    assert client.post("/api/runs/nope/budget", json={"budget": 5, "confirm": True}).status_code == 404


def test_unknown_shot_404(client: TestClient) -> None:
    run = make_run(client)
    client.post(f"/api/runs/{run['id']}/approve")
    wait_for_status(client, run["id"], "DRAFTS_READY")  # the run state check comes first

    assert client.post(f"/api/runs/{run['id']}/shots/nope/approve").status_code == 404


def test_outside_demo_mode_startup_fails(settings: Settings) -> None:
    real = settings.model_copy(update={"demo_mode": False})

    with pytest.raises(RuntimeError, match="Phase 2/3"):
        create_app(real)

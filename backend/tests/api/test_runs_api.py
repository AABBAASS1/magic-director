"""HTTP API tests: validation, error mapping and the full demo flow."""

import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.api.runs import _media_url
from app.config import Settings
from app.main import create_app
from app.runs.models import Job, JobKind, Run, RunStatus
from app.runs.service import RunService, Transition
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


def wait_for_drafts(client: TestClient, run_id: str) -> Json:
    """Poll until DRAFTS_READY, accepting the anchor when the run waits for it."""
    body: Json = {}
    for _ in range(150):
        body = client.get(f"/api/runs/{run_id}").json()
        if body["status"] == "DRAFTS_READY":
            return body
        if body["status"] == "ANCHOR_READY":
            client.post(f"/api/runs/{run_id}/anchor/accept")
        time.sleep(0.1)
    raise AssertionError(f"run never reached DRAFTS_READY; last status {body.get('status')}")


def approve_run(client: TestClient, run_id: str) -> Any:
    """POST approve with the budget and forecast total the Plan screen shows right now."""
    shown = client.get(f"/api/runs/{run_id}").json()
    forecast = shown.get("forecast")
    body = {"budget": shown.get("budget", 1), "forecast_total": forecast["total"] if forecast else 0}
    return client.post(f"/api/runs/{run_id}/approve", json=body)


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
    approve_run(client, run["id"])
    wait_for_drafts(client, run["id"])  # drafts are now charged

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
    approve_run(client, run["id"])
    wait_for_drafts(client, run["id"])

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
    assert approve_run(client, run["id"]).status_code == 409


def test_create_run_returns_plan_forecast_and_tally(client: TestClient) -> None:
    body = make_run(client)

    assert body["status"] == "PLANNED"
    assert body["budget"] == 2500
    assert body["demo_mode"] is True
    assert body["forecast"]["total"] == 1877
    assert body["tally"]["basis"] == "estimate"
    assert [shot["policy"] for shot in body["shots"]] == ["direct", "draft", "direct"]
    assert body["shots"][0]["model_reason"]
    assert body["shots"][0]["draft_url"] is None
    assert body["pause"] is None
    assert body["video_url"] is None


def test_end_to_end_demo_download(client: TestClient) -> None:
    run = make_run(client)
    run_id = run["id"]

    approve = approve_run(client, run_id)
    assert approve.status_code == 202
    drafts = wait_for_drafts(client, run_id)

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
    approve_run(client, run["id"])
    drafts = wait_for_drafts(client, run["id"])
    drafted = drafts["shots"][1]  # the only shot that drafts

    response = client.post(f"/api/runs/{run['id']}/shots/{drafted['id']}/reject")

    assert response.status_code == 202
    again = wait_for_drafts(client, run["id"])
    assert again["shots"][1]["draft_attempts"] == 2


def test_wrong_state_returns_409(client: TestClient) -> None:
    run = make_run(client)

    response = client.post(f"/api/runs/{run['id']}/finalize")

    assert response.status_code == 409
    assert "DRAFTS_READY" in response.json()["detail"]


def test_plan_edit_after_approval_returns_409(client: TestClient) -> None:
    run = make_run(client)
    approve_run(client, run["id"])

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
        if path.endswith("/nope/approve"):
            kwargs = {"json": {"budget": 2500, "forecast_total": 1877}}
        assert client.request(method, path, **kwargs).status_code == 404, path
    assert client.post("/api/runs/nope/budget", json={"budget": 5, "confirm": True}).status_code == 404


def test_unknown_shot_404(client: TestClient) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    wait_for_drafts(client, run["id"])  # the run state check comes first

    assert client.post(f"/api/runs/{run['id']}/shots/nope/approve").status_code == 404


def test_outside_demo_mode_startup_fails(settings: Settings) -> None:
    real = settings.model_copy(update={"demo_mode": False})

    with pytest.raises(RuntimeError, match="DEMO_MODE=false needs the real Magic Hour provider"):
        create_app(real)


# ---- double clicks and overlapping requests --------------------------------------


class RecordingScheduler:
    """Stands in for RenderScheduler: records render requests instead of running them.

    Lets a test send a second click while the first click's render has not started yet.
    """

    def __init__(self) -> None:
        self.requests: list[tuple[str, str, Callable[[], None]]] = []

    def request(self, run_id: str, kind: str, fn: Callable[[], None]) -> None:
        self.requests.append((run_id, kind, fn))

    def run_all(self) -> None:
        pending, self.requests = self.requests, []
        for _, _, fn in pending:
            fn()


def jobs_by_shot(app: FastAPI, run_id: str, kind: JobKind | None = None) -> dict[str, int]:
    with Session(app.state.engine) as session:
        jobs = session.exec(select(Job).where(Job.run_id == run_id)).all()
    counts: dict[str, int] = {}
    for job in jobs:
        if kind is None or job.kind == kind:
            counts[job.shot_id] = counts.get(job.shot_id, 0) + 1
    return counts


def run_to_drafts_approved(client: TestClient) -> Json:
    run = make_run(client)
    approve_run(client, run["id"])
    drafts = wait_for_drafts(client, run["id"])
    for shot in drafts["shots"]:
        client.post(f"/api/runs/{run['id']}/shots/{shot['id']}/approve")
    return drafts


def test_approve_twice_renders_one_review_job_per_shot(client: TestClient, app: FastAPI) -> None:
    run = make_run(client)

    first = approve_run(client, run["id"])
    second = approve_run(client, run["id"])

    assert (first.status_code, second.status_code) == (202, 202)
    wait_for_drafts(client, run["id"])
    counts = jobs_by_shot(app, run["id"])
    assert counts.pop("anchor") == 1  # the anchor image, made once before the drafts
    assert len(counts) == 3
    assert set(counts.values()) == {1}


def test_second_approve_schedules_nothing(client: TestClient, app: FastAPI) -> None:
    scheduler = RecordingScheduler()
    app.state.scheduler = scheduler
    run = make_run(client)

    approve_run(client, run["id"])
    approve_run(client, run["id"])

    assert [(run_id, kind) for run_id, kind, _ in scheduler.requests] == [(run["id"], "drafts")]


def test_reject_twice_second_is_409_and_one_render(client: TestClient, app: FastAPI) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    drafts = wait_for_drafts(client, run["id"])
    scheduler = RecordingScheduler()
    app.state.scheduler = scheduler  # hold the re-render so the second click lands first
    shot_id = drafts["shots"][1]["id"]

    first = client.post(f"/api/runs/{run['id']}/shots/{shot_id}/reject")
    second = client.post(f"/api/runs/{run['id']}/shots/{shot_id}/reject")
    scheduler.run_all()

    assert first.status_code == 202
    assert second.status_code == 409
    assert len(scheduler.requests) == 0
    assert jobs_by_shot(app, run["id"])[shot_id] == 2  # first draft + one re-render


def test_finalize_twice_renders_one_final_per_drafted_shot(
    client: TestClient, app: FastAPI
) -> None:
    drafts = run_to_drafts_approved(client)
    run_id = drafts["id"]
    scheduler = RecordingScheduler()
    app.state.scheduler = scheduler

    first = client.post(f"/api/runs/{run_id}/finalize")
    second = client.post(f"/api/runs/{run_id}/finalize")

    assert (first.status_code, second.status_code) == (202, 202)
    assert [kind for _, kind, _ in scheduler.requests] == ["finals"]
    scheduler.run_all()
    wait_for_status(client, run_id, "FINAL_READY")
    drafted = drafts["shots"][1]["id"]
    finals = jobs_by_shot(app, run_id, JobKind.FINAL)
    assert finals[drafted] == 1  # the drafted shot's one final render
    assert sum(finals.values()) == 3  # plus the two direct shots' review renders


def test_overlapping_approves_start_one_render(
    client: TestClient, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two approve requests in flight at once, both past their first read of the run."""
    run = make_run(client)
    both_inside = threading.Barrier(2, timeout=5)
    original_approve = RunService.approve
    original_render = RunService.render_drafts
    render_calls: list[str] = []

    def approve_after_both_arrive(
        self: RunService, run_id: str, budget: int, forecast_total: int
    ) -> Transition:
        both_inside.wait()  # neither request has changed the run yet
        return original_approve(self, run_id, budget=budget, forecast_total=forecast_total)

    def counting_render(self: RunService, run_id: str) -> None:
        render_calls.append(run_id)
        original_render(self, run_id)

    monkeypatch.setattr(RunService, "approve", approve_after_both_arrive)
    monkeypatch.setattr(RunService, "render_drafts", counting_render)

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(
            lambda _: approve_run(client, run["id"]), range(2)))

    assert [response.status_code for response in responses] == [202, 202]
    wait_for_status(client, run["id"], "ANCHOR_READY")
    assert render_calls == [run["id"]]  # one approve, one pass (the anchor)
    assert set(jobs_by_shot(app, run["id"]).values()) == {1}
    wait_for_drafts(client, run["id"])
    assert set(jobs_by_shot(app, run["id"]).values()) == {1}


def test_unexpected_background_error_fails_the_run(
    client: TestClient,
    app: FastAPI,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def explode(self: RunService, run_id: str) -> None:
        raise RuntimeError("kaboom")

    monkeypatch.setattr(RunService, "render_drafts", explode)
    run = make_run(client)

    with caplog.at_level(logging.ERROR):
        approve_run(client, run["id"])

    body = wait_for_status(client, run["id"], "FAILED")
    assert body["status"] == "FAILED"
    with Session(app.state.engine) as session:
        stored = session.get(Run, run["id"])
        assert stored is not None
        assert stored.pause_reason == "Unexpected error during rendering; see server log."
    assert any(record.exc_info and "kaboom" in str(record.exc_info[1])
               for record in caplog.records)


# ---- static media and small validation gaps ---------------------------------------


@pytest.mark.parametrize("path", [
    "/api/media/../secret.txt",
    "/api/media/%2e%2e/secret.txt",
    "/api/media/%2e%2e%2fsecret.txt",
    "/api/media/..%2fsecret.txt",
])
def test_media_refuses_path_traversal(client: TestClient, settings: Settings, path: str) -> None:
    secret = settings.media_dir.parent / "secret.txt"
    secret.write_text("top secret")

    response = client.get(path)

    assert response.status_code in (400, 404)
    assert "top secret" not in response.text


def test_raise_budget_confirm_must_be_a_real_boolean(client: TestClient) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    wait_for_drafts(client, run["id"])

    for confirm in ["true", 1, "yes"]:
        response = client.post(
            f"/api/runs/{run['id']}/budget", json={"budget": 5000, "confirm": confirm})
        assert response.status_code == 422, confirm
    assert client.get(f"/api/runs/{run['id']}").json()["budget"] == 2500


def test_preset_longer_than_100_chars_is_422(client: TestClient, planner: SpyPlanner) -> None:
    response = client.post("/api/runs", json={"idea": "A bottle ad", "preset": "p" * 101})

    assert response.status_code == 422
    assert planner.route_calls == 0


def test_video_missing_on_disk_is_409(client: TestClient, app: FastAPI) -> None:
    drafts = run_to_drafts_approved(client)
    client.post(f"/api/runs/{drafts['id']}/finalize")
    wait_for_status(client, drafts["id"], "FINAL_READY")
    with Session(app.state.engine) as session:
        stored = session.get(Run, drafts["id"])
        assert stored is not None and stored.status == RunStatus.FINAL_READY
        assert stored.video_path is not None
        Path(stored.video_path).unlink()

    response = client.get(f"/api/runs/{drafts['id']}/video")

    assert response.status_code == 409
    assert "missing" in response.json()["detail"].lower()


def test_media_url_outside_media_dir_is_none(settings: Settings, tmp_path: Path) -> None:
    assert _media_url(settings, str(tmp_path / "elsewhere" / "clip.mp4")) is None
    inside = settings.media_dir / "run" / "job.mp4"
    assert _media_url(settings, str(inside)) == "/api/media/run/job.mp4"


def test_list_runs_empty(client: TestClient) -> None:
    response = client.get("/api/runs")

    assert response.status_code == 200
    assert response.json() == []


def test_list_runs_newest_first_with_summary_fields(client: TestClient) -> None:
    first = make_run(client, "First idea " + "z" * 200)
    second = make_run(client, "Second idea")

    body = client.get("/api/runs").json()

    assert [r["id"] for r in body] == [second["id"], first["id"]]
    assert set(body[0]) == {"id", "idea", "status", "budget", "spent", "created_at"}
    assert body[1]["idea"] == ("First idea " + "z" * 200)[:120]
    assert body[0]["status"] == "PLANNED"
    assert (body[0]["budget"], body[0]["spent"]) == (2500, 0)


def test_list_runs_default_limit_is_10(client: TestClient) -> None:
    for n in range(12):
        make_run(client, f"Idea {n}")

    assert len(client.get("/api/runs").json()) == 10
    assert len(client.get("/api/runs?limit=3").json()) == 3


@pytest.mark.parametrize("limit", [0, -1, 51, "abc"])
def test_list_runs_limit_bounds(client: TestClient, limit: object) -> None:
    assert client.get(f"/api/runs?limit={limit}").status_code == 422


def test_list_runs_limit_50_is_allowed(client: TestClient) -> None:
    assert client.get("/api/runs?limit=50").status_code == 200


# ---- fix round 1 (critique F2, F4, F12, F18) --------------------------------------


def test_pause_offers_cover_next_and_cover_rest(client: TestClient) -> None:
    """Budget 300: shot 1 (288) renders, then shot 2's draft (192) does not fit in 12."""
    run = make_run(client)
    client.patch(f"/api/runs/{run['id']}/plan", json={"budget": 300})
    approve_run(client, run["id"])
    wait_for_status(client, run["id"], "ANCHOR_READY")
    client.post(f"/api/runs/{run['id']}/anchor/accept")
    paused = wait_for_status(client, run["id"], "PAUSED_BUDGET")

    pause = paused["pause"]
    assert (pause["needed"], pause["stage"]) == (192, "drafts")
    # Forecast 1,877 minus 293 committed (the 5-credit anchor and the 288 shot) = 1,584 left.
    assert pause["to_finish"] == 1584
    assert pause["cover_next_budget"] == 5 + 288 + 192
    assert pause["cover_rest_budget"] == 1877

    raised = client.post(
        f"/api/runs/{run['id']}/budget",
        json={"budget": pause["cover_rest_budget"], "confirm": True},
    )
    assert raised.status_code == 200
    drafts = wait_for_drafts(client, run["id"])
    for shot in drafts["shots"]:
        client.post(f"/api/runs/{run['id']}/shots/{shot['id']}/approve")
    client.post(f"/api/runs/{run['id']}/finalize")
    final = wait_for_status(client, run["id"], "FINAL_READY")
    assert final["tally"]["spent"] == 5 + 1488


def test_forecast_and_shots_carry_finalize_cost_and_per_shot_spend(client: TestClient) -> None:
    run = make_run(client)
    assert run["forecast"]["finalize_cost"] == 720
    assert [shot["spent"] for shot in run["shots"]] == [0, 0, 0]

    approve_run(client, run["id"])
    drafts = wait_for_drafts(client, run["id"])
    for shot in drafts["shots"]:
        client.post(f"/api/runs/{run['id']}/shots/{shot['id']}/approve")
    client.post(f"/api/runs/{run['id']}/finalize")
    final = wait_for_status(client, run["id"], "FINAL_READY")

    assert [shot["spent"] for shot in final["shots"]] == [288, 192 + 720, 288]
    # The anchor image belongs to the run, not to a shot: it is the 5 outside the receipt rows.
    assert sum(shot["spent"] for shot in final["shots"]) + 5 == final["tally"]["spent"]
    assert final["tally"]["baseline_actual"] == 1296 + 5
    assert (final["tally"]["forecast_left"], final["tally"]["closed"]) == (0, True)


def test_shot_spent_formula_spells_each_charge(client: TestClient) -> None:
    """The Export receipt's Renders cell (critique F24): count × unit price per charge."""
    run = make_run(client)
    assert [shot["spent_formula"] for shot in run["shots"]] == ["0", "0", "0"]

    approve_run(client, run["id"])
    drafts = wait_for_drafts(client, run["id"])
    client.post(f"/api/runs/{run['id']}/shots/{drafts['shots'][1]['id']}/reject")
    drafts = wait_for_drafts(client, run["id"])
    for shot in drafts["shots"]:
        client.post(f"/api/runs/{run['id']}/shots/{shot['id']}/approve")
    client.post(f"/api/runs/{run['id']}/finalize")
    final = wait_for_status(client, run["id"], "FINAL_READY")

    assert [shot["spent_formula"] for shot in final["shots"]] == [
        "1 × 288 = 288",
        "2 × 192 + 1 × 720 = 1,104",
        "1 × 288 = 288",
    ]
    assert [shot["spent"] for shot in final["shots"]] == [288, 1104, 288]


# ---- approve carries the numbers on screen; budget upper bound ----------------------


def test_approve_with_stale_numbers_is_409_and_nothing_renders(
    client: TestClient, app: FastAPI
) -> None:
    run = make_run(client)
    client.patch(f"/api/runs/{run['id']}/plan", json={"budget": 3000})

    # The tab still shows the old budget of 2,500.
    response = client.post(
        f"/api/runs/{run['id']}/approve", json={"budget": 2500, "forecast_total": 1877}
    )

    assert response.status_code == 409
    assert "3,000" in response.json()["detail"]
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "PLANNED"
    assert jobs_by_shot(app, run["id"]) == {}


def test_approve_without_the_shown_numbers_is_422(client: TestClient) -> None:
    run = make_run(client)

    assert client.post(f"/api/runs/{run['id']}/approve").status_code == 422
    assert client.get(f"/api/runs/{run['id']}").json()["status"] == "PLANNED"


def test_budget_above_ten_million_is_422_not_500(client: TestClient) -> None:
    run = make_run(client)

    plan = client.patch(f"/api/runs/{run['id']}/plan", json={"budget": 10_000_001})
    approve_run(client, run["id"])
    wait_for_drafts(client, run["id"])
    raised = client.post(
        f"/api/runs/{run['id']}/budget", json={"budget": 10**30, "confirm": True}
    )
    at_cap = client.post(
        f"/api/runs/{run['id']}/budget", json={"budget": 10_000_000, "confirm": True}
    )

    assert (plan.status_code, raised.status_code, at_cap.status_code) == (422, 422, 200)


def test_demo_drafts_flag_one_shot_without_changing_credits(client: TestClient) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    body = wait_for_drafts(client, run["id"])
    checks = [shot["check"] for shot in body["shots"]]
    assert [c["flagged"] for c in checks] == [False, True, False]
    assert checks[1]["label"] == "the product in use missing"
    assert checks[1]["items"][0]["note"] == "Product not shown in use"
    assert body["forecast"]["total"] == 1877  # a flag never changes the money
    # Flagged or not, the shot can still be approved.
    flagged = body["shots"][1]
    assert client.post(f"/api/runs/{run['id']}/shots/{flagged['id']}/approve").status_code == 200

"""The anchor routes: upload (multipart), regenerate, and what GET shows."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.runs.service import RunService
from tests.anchor.test_anchor import JPEG, MB, PNG
from tests.api.test_runs_api import approve_run, make_run, wait_for_status


def upload(client: TestClient, run_id: str, data: bytes, name: str = "photo.png",
           content_type: str = "image/png"):  # type: ignore[no-untyped-def]
    return client.post(f"/api/runs/{run_id}/anchor", files={"file": (name, data, content_type)})


def test_upload_replaces_the_anchor_and_drops_the_5(client: TestClient) -> None:
    run = make_run(client)
    assert run["forecast"]["total"] == 1877
    assert run["anchor_url"] is None and run["anchor_source"] == "generated"

    response = upload(client, run["id"], PNG, name="../../etc/passwd.png")

    assert response.status_code == 200
    body = response.json()
    assert (body["forecast"]["total"], body["forecast"]["anchor"]) == (1872, 0)
    assert body["anchor_source"] == "uploaded"
    # Server-chosen name under the run's folder, never the client's filename.
    assert body["anchor_url"].startswith(f"/api/media/{run['id']}/anchor-")
    assert "passwd" not in body["anchor_url"]
    assert client.get(body["anchor_url"]).content == PNG


def test_upload_validation_returns_422_and_keeps_nothing(client: TestClient) -> None:
    run = make_run(client)
    for data, name, kind in [
        (b"GIF89a" + b"\x00" * 64, "a.gif", "image/gif"),
        (b"<svg></svg>", "a.svg", "image/svg+xml"),
        (b"MZ\x90\x00" + b"\x00" * 64, "a.png", "image/png"),
        (b"", "a.png", "image/png"),
        (PNG + b"\x00" * (11 * MB), "a.png", "image/png"),
    ]:
        response = upload(client, run["id"], data, name, kind)
        assert response.status_code == 422, name
        assert response.json()["detail"]
    after = client.get(f"/api/runs/{run['id']}").json()
    assert after["anchor_url"] is None
    assert after["forecast"]["total"] == 1877


def test_upload_without_a_file_is_422(client: TestClient) -> None:
    run = make_run(client)
    assert client.post(f"/api/runs/{run['id']}/anchor").status_code == 422


def test_upload_after_approval_is_409(client: TestClient) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    wait_for_status(client, run["id"], "DRAFTS_READY")
    assert upload(client, run["id"], JPEG, "a.jpg", "image/jpeg").status_code == 409


def test_a_generated_run_shows_its_anchor_and_cannot_regenerate_after_drafts(
    client: TestClient,
) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    done = wait_for_status(client, run["id"], "DRAFTS_READY")

    assert done["anchor_url"].startswith(f"/api/media/{run['id']}/")
    assert done["anchor_can_regenerate"] is False
    assert client.get(done["anchor_url"]).content.startswith(b"\x89PNG")
    assert client.post(f"/api/runs/{run['id']}/anchor/regenerate").status_code == 409


def test_regenerate_runs_once_in_the_window_and_the_second_call_is_409(
    app: FastAPI, client: TestClient
) -> None:
    run = make_run(client)
    # Reach the window (anchor made, no draft started) without the background drafts pass.
    with Session(app.state.engine) as session:
        service = RunService(session, app.state.planner, app.state.catalog, app.state.gate,
                             app.state.settings)
        stored = service.get_run(run["id"])
        service.approve(run["id"], budget=stored.budget, forecast_total=1877)
        service.render_anchor(run["id"])
    window = client.get(f"/api/runs/{run['id']}").json()
    assert window["anchor_can_regenerate"] is True

    first = client.post(f"/api/runs/{run['id']}/anchor/regenerate")
    assert first.status_code == 202
    done = wait_for_status(client, run["id"], "DRAFTS_READY")
    assert done["tally"]["spent"] == 10 + 192 + 288 + 288
    assert client.post(f"/api/runs/{run['id']}/anchor/regenerate").status_code == 409

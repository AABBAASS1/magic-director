"""The anchor routes: upload (multipart), regenerate, and what GET shows."""

from fastapi.testclient import TestClient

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
    wait_for_status(client, run["id"], "ANCHOR_READY")
    assert upload(client, run["id"], JPEG, "a.jpg", "image/jpeg").status_code == 409


def test_approve_stops_at_the_anchor_and_accept_starts_the_drafts(client: TestClient) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    waiting = wait_for_status(client, run["id"], "ANCHOR_READY")

    assert waiting["anchor_url"].startswith(f"/api/media/{run['id']}/")
    assert waiting["anchor_can_regenerate"] is True
    assert waiting["tally"]["spent"] == 5
    assert client.get(waiting["anchor_url"]).content.startswith(b"\x89PNG")

    accepted = client.post(f"/api/runs/{run['id']}/anchor/accept")
    assert accepted.status_code == 202
    assert accepted.json()["status"] == "DRAFTING"
    done = wait_for_status(client, run["id"], "DRAFTS_READY")
    assert done["anchor_can_regenerate"] is False
    assert done["tally"]["spent"] == 5 + 192 + 288 + 288
    # A repeat changes nothing and does not buy anything twice.
    assert client.post(f"/api/runs/{run['id']}/anchor/accept").status_code == 202
    assert client.get(f"/api/runs/{run['id']}").json()["tally"]["spent"] == 5 + 192 + 288 + 288
    assert client.post(f"/api/runs/{run['id']}/anchor/regenerate").status_code == 409


def test_accept_before_the_anchor_exists_is_409(client: TestClient) -> None:
    run = make_run(client)
    assert client.post(f"/api/runs/{run['id']}/anchor/accept").status_code == 409


def test_regenerate_runs_once_at_the_checkpoint_and_the_second_call_is_409(
    client: TestClient,
) -> None:
    run = make_run(client)
    approve_run(client, run["id"])
    wait_for_status(client, run["id"], "ANCHOR_READY")

    first = client.post(f"/api/runs/{run['id']}/anchor/regenerate")
    assert first.status_code == 202
    again = wait_for_regenerated(client, run["id"])
    assert again["status"] == "ANCHOR_READY"
    assert again["tally"]["spent"] == 10
    assert again["anchor_can_regenerate"] is False
    assert client.post(f"/api/runs/{run['id']}/anchor/regenerate").status_code == 409
    client.post(f"/api/runs/{run['id']}/anchor/accept")
    done = wait_for_status(client, run["id"], "DRAFTS_READY")
    assert done["tally"]["spent"] == 10 + 192 + 288 + 288


def wait_for_regenerated(client: TestClient, run_id: str) -> dict:  # type: ignore[type-arg]
    import time

    for _ in range(200):
        body = client.get(f"/api/runs/{run_id}").json()
        if body["status"] == "ANCHOR_READY" and body["tally"]["spent"] == 10:
            return body  # type: ignore[no-any-return]
        time.sleep(0.05)
    raise AssertionError("the regenerated anchor never arrived")


def test_an_oversized_content_length_is_refused_before_the_body_is_read(
    client: TestClient,
) -> None:
    run = make_run(client)
    response = client.post(
        f"/api/runs/{run['id']}/anchor",
        content=b"tiny",  # the declared length is what is judged, not what arrives
        headers={"content-type": "multipart/form-data; boundary=x",
                 "content-length": str(50 * MB)},
    )
    assert response.status_code == 422
    assert "10 MB" in response.json()["detail"]

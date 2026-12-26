"""Drive a run over HTTP, for tests about what comes after the finished video."""

import time
from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from tests.api.test_runs_api import approve_run, make_run, wait_for_drafts

Json = dict[str, Any]


def wait_until(client: TestClient, run_id: str, done: Callable[[Json], bool]) -> Json:
    body: Json = {}
    for _ in range(300):
        body = client.get(f"/api/runs/{run_id}").json()
        if done(body):
            return body
        time.sleep(0.1)
    raise AssertionError(f"gave up waiting; last status {body.get('status')}, edit {body.get('edit')}")


def finish_run(client: TestClient) -> Json:
    run_id = make_run(client)["id"]
    client.patch(f"/api/runs/{run_id}/plan", json={"final_resolution": "480p"})  # quick to join
    approve_run(client, run_id)
    for shot in wait_for_drafts(client, run_id)["shots"]:
        client.post(f"/api/runs/{run_id}/shots/{shot['id']}/approve")
    client.post(f"/api/runs/{run_id}/finalize")
    return wait_until(client, run_id, lambda run: run["status"] == "FINAL_READY")

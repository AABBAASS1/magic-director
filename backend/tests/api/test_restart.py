"""A server restart mid-render: the run continues to FINAL_READY, held credits stay held."""

import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.catalog.catalog import Catalog
from app.config import Settings
from app.db import init_db, make_engine
from app.main import create_app
from app.planning.fake import FakePlanner
from app.providers.fake import FakeVideoProvider
from app.runs.models import Job, JobKind, JobState, RunStatus, ShotRow, ShotStatus
from app.runs.service import RunService
from app.spend.gate import SpendGate
from tests.conftest import QuickClipProvider
from tests.runs.helpers import approve_and_accept

IDEA = "A 30-second ad for a reusable water bottle"


def wait_for_status(client: TestClient, run_id: str, status: str) -> Any:
    body: Any = {}
    for _ in range(100):
        body = client.get(f"/api/runs/{run_id}").json()
        if body["status"] == status:
            return body
        time.sleep(0.1)
    raise AssertionError(f"run never reached {status}; last status {body.get('status')}")


def test_restart_mid_drafts_continues_to_final_ready_with_held_credits_kept(
    settings: Settings, catalog: Catalog, provider: FakeVideoProvider, tiny_clip: Path
) -> None:
    # Before the "crash": the drafts were rendered, then shot 3 was being rendered
    # again (its job only RESERVED) and shot 2's re-render was out at the provider.
    engine = make_engine(settings.database_url)
    init_db(engine)
    with Session(engine) as before:
        service = RunService(before, FakePlanner(), catalog, SpendGate(provider), settings)
        run = service.create_run(IDEA, None)
        run_id = run.id
        approve_and_accept(service, run_id)  # the anchor is accepted before drafts
        service.render_drafts(run_id)
        shots = sorted(before.exec(select(ShotRow).where(ShotRow.run_id == run_id)).all(),
                       key=lambda shot: shot.index)
        shots[1].status = ShotStatus.DRAFTING
        shots[2].status = ShotStatus.DRAFTING
        lost = Job(run_id=run_id, shot_id=shots[1].id, kind=JobKind.DRAFT, model=shots[1].model,
                   resolution="480p", seconds=4, prompt="p", quote=192,
                   state=JobState.SUBMITTED, provider_job_id="fake-from-the-old-process")
        never_sent = Job(run_id=run_id, shot_id=shots[2].id, kind=JobKind.FINAL,
                         model=shots[2].model, resolution="1080p", seconds=4, prompt="p",
                         quote=288, state=JobState.RESERVED)
        before.add(lost)
        before.add(never_sent)
        run.status = RunStatus.DRAFTING  # the process died mid-pass
        before.commit()
        lost_id, failed_shot_id = lost.id, shots[1].id

    # The restart. A fresh provider, as in demo mode: it knows nothing of old jobs.
    app = create_app(settings)
    app.state.gate = SpendGate(QuickClipProvider(catalog, tiny_clip))
    with TestClient(app) as client:
        drafts = wait_for_status(client, run_id, "DRAFTS_READY")
        assert [shot["status"] for shot in drafts["shots"]] == [
            "DRAFT_READY", "FAILED", "DRAFT_READY"]
        assert drafts["tally"]["reserved"] == 192

        # The user regenerates the failed shot, approves everything and finishes.
        client.post(f"/api/runs/{run_id}/shots/{failed_shot_id}/reject")
        drafts = wait_for_status(client, run_id, "DRAFTS_READY")
        for shot in drafts["shots"]:
            client.post(f"/api/runs/{run_id}/shots/{shot['id']}/approve")
        client.post(f"/api/runs/{run_id}/finalize")
        final = wait_for_status(client, run_id, "FINAL_READY")

    assert final["tally"]["reserved"] == 192  # the lost job's credits were never freed
    assert final["tally"]["spent"] + final["tally"]["reserved"] <= final["budget"]
    with Session(engine) as check:
        still_held = check.get(Job, lost_id)
        assert still_held is not None
        assert still_held.state == JobState.SUBMITTED

"""Per-shot feedback over HTTP: propose, confirm, cancel (spec F15).

Money rules: a confirm re-rolls only through the existing reject path (gate, cap, pause);
a proposal, a cancel and a refused confirm buy nothing.
"""

from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from app.runs.models import Job, PromptChange
from tests.api.test_runs_api import (
    Json,
    approve_run,
    make_run,
    wait_for_drafts,
    wait_for_status,
)

Shots = list[Json]


def drafts_run(client: TestClient) -> Json:
    run = make_run(client)
    approve_run(client, run["id"])
    return wait_for_drafts(client, run["id"])


def feedback(client: TestClient, run: Json, shot_index: int, text: str = "Make the bottle bigger") -> Any:
    shot = run["shots"][shot_index]
    return client.post(f"/api/runs/{run['id']}/shots/{shot['id']}/feedback", json={"feedback": text})


def confirm(client: TestClient, run: Json, shot_index: int, change_id: str, quote: int) -> Any:
    shot = run["shots"][shot_index]
    return client.post(
        f"/api/runs/{run['id']}/shots/{shot['id']}/feedback/{change_id}/confirm",
        json={"quote": quote},
    )


def job_count(app: FastAPI, run_id: str) -> int:
    with Session(app.state.engine) as session:
        return len(session.exec(select(Job).where(Job.run_id == run_id)).all())


def test_feedback_rewrites_only_that_shot(client: TestClient) -> None:
    run = drafts_run(client)
    before = run["shots"]
    spent_before = run["tally"]["spent"]

    proposed = feedback(client, run, 2)
    assert proposed.status_code == 201
    change = proposed.json()
    assert change["status"] == "proposed" and change["source"] == "user"
    assert change["feedback"] == "Make the bottle bigger"
    assert change["old_prompt"] == before[2]["prompt"]
    assert change["new_prompt"] != change["old_prompt"]
    assert change["quote"] > 0
    # Proposing is free: nothing was bought, and the shot still shows its old prompt.
    shown = client.get(f"/api/runs/{run['id']}").json()
    assert shown["tally"]["spent"] == spent_before
    assert shown["shots"][2]["prompt"] == before[2]["prompt"]
    assert shown["shots"][2]["proposal"]["id"] == change["id"]

    accepted = confirm(client, run, 2, change["id"], change["quote"])
    assert accepted.status_code == 202
    after = wait_for_drafts(client, run["id"])

    for index in (0, 1):  # every other shot is byte-identical
        assert after["shots"][index]["prompt"] == before[index]["prompt"]
    this = after["shots"][2]
    assert this["prompt"] == change["new_prompt"]
    for key in ("covers", "model", "seconds", "description", "policy"):
        assert this[key] == before[2][key]
    assert after["tally"]["spent"] == spent_before + change["quote"]
    assert this["proposal"] is None
    assert [(h["status"], h["feedback"]) for h in this["history"]] == [
        ("applied", "Make the bottle bigger")
    ]


def test_confirm_rerolls_through_gate_and_cap(client: TestClient, app: FastAPI) -> None:
    run = make_run(client)
    client.patch(f"/api/runs/{run['id']}/plan", json={"budget": 900})
    approve_run(client, run["id"])
    ready = wait_for_drafts(client, run["id"])
    assert ready["tally"]["spent"] == 773
    change = feedback(client, ready, 2).json()
    jobs_before = job_count(app, run["id"])

    assert confirm(client, ready, 2, change["id"], change["quote"]).status_code == 202
    paused = wait_for_status(client, run["id"], "PAUSED_BUDGET")

    assert paused["tally"]["spent"] == 773  # the gate refused: nothing was bought
    assert paused["pause"]["needed"] == change["quote"]
    assert job_count(app, run["id"]) == jobs_before  # and no job was even reserved
    assert paused["tally"]["spent"] <= paused["budget"]


def test_cancel_keeps_old_prompt(client: TestClient, app: FastAPI) -> None:
    run = drafts_run(client)
    old = run["shots"][2]["prompt"]
    change = feedback(client, run, 2).json()
    jobs_before = job_count(app, run["id"])
    shot_id = run["shots"][2]["id"]

    cancelled = client.post(f"/api/runs/{run['id']}/shots/{shot_id}/feedback/{change['id']}/cancel")

    assert cancelled.status_code == 204
    after = client.get(f"/api/runs/{run['id']}").json()
    assert after["status"] == "DRAFTS_READY"
    assert after["shots"][2]["prompt"] == old
    assert after["shots"][2]["proposal"] is None
    assert [h["status"] for h in after["shots"][2]["history"]] == ["cancelled"]
    assert job_count(app, run["id"]) == jobs_before
    # A cancelled proposal can no longer be confirmed.
    assert confirm(client, run, 2, change["id"], change["quote"]).status_code == 409


def test_feedback_rejected_while_rendering(client: TestClient, app: FastAPI) -> None:
    run = make_run(client)
    shot_id = run["shots"][0]["id"]
    # Planned, not yet approved: nothing to give feedback on.
    assert client.post(f"/api/runs/{run['id']}/shots/{shot_id}/feedback",
                       json={"feedback": "x"}).status_code == 409
    approve_run(client, run["id"])
    wait_for_status(client, run["id"], "ANCHOR_READY")  # drafts not bought yet
    assert client.post(f"/api/runs/{run['id']}/shots/{shot_id}/feedback",
                       json={"feedback": "x"}).status_code == 409
    ready = wait_for_drafts(client, run["id"])
    # An approved shot is done: it can't be given feedback either.
    client.post(f"/api/runs/{run['id']}/shots/{ready['shots'][0]['id']}/approve")
    assert feedback(client, ready, 0).status_code == 409
    with Session(app.state.engine) as session:
        assert session.exec(select(PromptChange).where(PromptChange.shot_id == shot_id)).all() == []


def test_confirm_with_stale_quote_conflicts(client: TestClient, app: FastAPI) -> None:
    run = drafts_run(client)
    change = feedback(client, run, 2).json()
    jobs_before = job_count(app, run["id"])

    stale = confirm(client, run, 2, change["id"], change["quote"] + 1)

    assert stale.status_code == 409
    assert str(change["quote"]) in stale.json()["detail"].replace(",", "")
    assert job_count(app, run["id"]) == jobs_before
    shown = client.get(f"/api/runs/{run['id']}").json()
    assert shown["status"] == "DRAFTS_READY"
    assert shown["shots"][2]["prompt"] == run["shots"][2]["prompt"]
    # The proposal is still there with its current price; confirming with that works.
    assert shown["shots"][2]["proposal"]["quote"] == change["quote"]
    assert confirm(client, run, 2, change["id"], change["quote"]).status_code == 202


def test_only_the_latest_proposal_can_be_confirmed(client: TestClient) -> None:
    run = drafts_run(client)
    first = feedback(client, run, 2, "bigger").json()
    second = feedback(client, run, 2, "smaller").json()

    assert confirm(client, run, 2, first["id"], first["quote"]).status_code == 409
    shown = client.get(f"/api/runs/{run['id']}").json()["shots"][2]
    assert shown["proposal"]["id"] == second["id"]
    assert [h["status"] for h in shown["history"]] == ["cancelled"]
    assert confirm(client, run, 2, second["id"], second["quote"]).status_code == 202


def test_feedback_after_finals_conflicts(client: TestClient, app: FastAPI) -> None:
    run = drafts_run(client)
    change = feedback(client, run, 0).json()
    client.post(f"/api/runs/{run['id']}/shots/{run['shots'][0]['id']}/feedback/{change['id']}/cancel")
    pending = feedback(client, run, 2).json()  # left open, then finals start
    for shot in run["shots"]:
        client.post(f"/api/runs/{run['id']}/shots/{shot['id']}/approve")
    assert client.post(f"/api/runs/{run['id']}/finalize").status_code == 202
    jobs_before = job_count(app, run["id"])

    after_finals = client.get(f"/api/runs/{run['id']}").json()
    assert after_finals["status"] in ("FINALIZING", "FINAL_READY")
    assert feedback(client, after_finals, 1).status_code == 409
    assert confirm(client, after_finals, 2, pending["id"], pending["quote"]).status_code == 409
    wait_for_status(client, run["id"], "FINAL_READY")
    assert job_count(app, run["id"]) >= jobs_before  # only the finals, nothing for feedback
    final = client.get(f"/api/runs/{run['id']}").json()
    assert final["shots"][2]["prompt"] == run["shots"][2]["prompt"]


def test_feedback_text_is_validated_and_stripped(client: TestClient) -> None:
    run = drafts_run(client)
    for bad in ("", "   ", "x" * 501):
        assert feedback(client, run, 2, bad).status_code == 422
    ok = feedback(client, run, 2, "  " + "x" * 500 + "  ")
    assert ok.status_code == 201
    assert ok.json()["feedback"] == "x" * 500


def test_unknown_shot_or_change_is_404(client: TestClient) -> None:
    run = drafts_run(client)
    assert client.post(f"/api/runs/{run['id']}/shots/nope/feedback",
                       json={"feedback": "x"}).status_code == 404
    shot_id = run["shots"][2]["id"]
    assert client.post(f"/api/runs/{run['id']}/shots/{shot_id}/feedback/nope/confirm",
                       json={"quote": 1}).status_code == 404
    assert client.post(f"/api/runs/{run['id']}/shots/{shot_id}/feedback/nope/cancel").status_code == 404


def test_flag_proposes_fix_without_spending(client: TestClient, app: FastAPI) -> None:
    """Demo mode flags shot 1's first draft; the fix is proposed, never bought."""
    run = drafts_run(client)

    flagged = run["shots"][1]
    assert flagged["check"]["flagged"] is True
    proposal = flagged["proposal"]
    assert proposal["source"] == "check" and proposal["status"] == "proposed"
    assert proposal["feedback"] == "the product in use missing: Product not shown in use"
    assert proposal["old_prompt"] == flagged["prompt"]
    assert proposal["new_prompt"] != flagged["prompt"]
    assert proposal["quote"] > 0
    assert run["shots"][0]["proposal"] is None and run["shots"][2]["proposal"] is None
    # Nothing was bought for it: the anchor and three drafts, 773 credits, as before.
    assert job_count(app, run["id"]) == 4
    assert run["tally"]["spent"] == 773
    # It sits there until the user decides; waiting changes nothing.
    again = client.get(f"/api/runs/{run['id']}").json()
    assert again["tally"]["spent"] == 773 and job_count(app, run["id"]) == 4

    # Confirming it is the user's click: now (and only now) it buys the re-roll.
    assert confirm(client, run, 1, proposal["id"], proposal["quote"]).status_code == 202
    done = wait_for_drafts(client, run["id"])
    assert done["tally"]["spent"] == 773 + proposal["quote"]
    assert done["shots"][1]["prompt"] == proposal["new_prompt"]
    assert [(h["source"], h["status"]) for h in done["shots"][1]["history"]] == [("check", "applied")]


def test_plain_regenerate_retires_the_open_proposal(client: TestClient, app: FastAPI) -> None:
    """A rewrite was written against the old draft; after a plain Regenerate it no longer
    applies, so it is cancelled and can't be confirmed later."""
    run = drafts_run(client)
    change = feedback(client, run, 2).json()
    shot_id = run["shots"][2]["id"]

    assert client.post(f"/api/runs/{run['id']}/shots/{shot_id}/reject").status_code < 300
    after = wait_for_drafts(client, run["id"])

    assert after["shots"][2]["proposal"] is None
    assert [h["status"] for h in after["shots"][2]["history"]] == ["cancelled"]
    assert confirm(client, after, 2, change["id"], change["quote"]).status_code == 409

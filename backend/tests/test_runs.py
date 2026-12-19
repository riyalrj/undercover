import pytest
from sqlalchemy import select

from backend.database import connect, runs

SETTINGS = {"agents": 3, "model": "openrouter/free", "reasoning_effort": "none"}


@pytest.fixture
def dispatch(client):
    """Start the record of a dispatch, and return its id."""

    def start():
        response = client.post("/api/runs/dispatches", json=SETTINGS)
        assert response.status_code == 201
        return response.json()["run_id"]

    return start


@pytest.fixture
def worked(client):
    """Record some time and cost for a claim, in a run or in none."""

    def record(claim_id, run_id, seconds, cost):
        spent = {"seconds": seconds, "cost": cost}
        tokens = {"input_tokens": 1000, "output_tokens": 100}
        url = f"/api/claims/{claim_id}/work"
        client.post(url, json={"run_id": run_id, **spent, **tokens})

    return record


def latest(client):
    return client.get("/api/dispatches/latest").json()


def start(client, claim_id):
    client.post(f"/api/claims/{claim_id}/start", json={"thread_id": "one"})


def test_no_dispatch_yet(client):
    assert latest(client) is None


def test_a_dispatch_from_start_to_finish(client, dispatch):
    run_id = dispatch()
    run = latest(client)
    assert SETTINGS.items() <= run.items()
    assert run["status"] == "running"
    assert run["finished_at"] is None
    assert run["seconds"] is None
    assert run["cost"] == 0
    assert len(run["claims"]) == 25

    client.post(f"/api/runs/{run_id}/finish")
    run = latest(client)
    assert run["status"] == "finished"
    assert run["finished_at"]
    assert run["seconds"] >= 0


def test_a_dispatch_takes_claims_in_progress_then_waiting_ones(client, dispatch):
    start(client, "CLM-1008")
    start(client, "CLM-1009")
    decision = {
        "reason": "Not covered.",
        "policy_section": "9. General exclusions",
        "decision": "decline",
        "payout": 0,
    }
    client.post("/api/claims/CLM-1009/decision", json=decision)
    run_id = dispatch()
    claims = client.get(f"/api/runs/{run_id}/claims").json()
    assert claims == latest(client)["claims"]
    ids = [claim["claim_id"] for claim in claims]
    assert len(ids) == 24
    assert ids[0] == "CLM-1008"
    assert "CLM-1009" not in ids


def test_what_each_claim_took(client, dispatch, worked):
    run_id = dispatch()
    worked("CLM-1001", run_id, 4.5, 0.002)
    worked("CLM-1001", run_id, 3.0, 0.001)
    worked("CLM-1002", run_id, 2.0, 0.004)
    worked("CLM-1002", None, 60, 0.5)
    run = latest(client)
    claims = {claim["claim_id"]: claim for claim in run["claims"]}
    assert claims["CLM-1001"]["seconds"] == 7.5
    assert claims["CLM-1001"]["cost"] == pytest.approx(0.003)
    assert claims["CLM-1001"]["started_at"]
    assert claims["CLM-1002"]["seconds"] == 2.0
    assert claims["CLM-1003"]["seconds"] == 0
    assert claims["CLM-1003"]["started_at"] is None
    assert run["cost"] == pytest.approx(0.007)


def test_a_new_run_closes_one_that_was_left_open(client, dispatch):
    first = dispatch()
    second = dispatch()
    with connect() as db:
        statuses = dict(db.execute(select(runs.c.run_id, runs.c.status)).all())
    assert statuses == {first: "stopped", second: "running"}
    assert latest(client)["run_id"] == second


@pytest.mark.parametrize("agents", [0, 26])
def test_how_many_agents_a_dispatch_can_have(client, agents):
    new = {**SETTINGS, "agents": agents}
    assert client.post("/api/runs/dispatches", json=new).status_code == 422


def test_a_run_that_was_never_started(client):
    missing = client.post("/api/runs/99/finish")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "There is no run 99."

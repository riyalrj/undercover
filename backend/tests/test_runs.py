import httpx
import pytest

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


def decide(client, claim_id, decision, payout=0):
    start(client, claim_id)
    body = {
        "reason": "The wording says so.",
        "policy_section": "9. General exclusions",
        "decision": decision,
        "payout": payout,
    }
    client.post(f"/api/claims/{claim_id}/decision", json=body)


def fail(client, claim_id):
    start(client, claim_id)
    client.post(f"/api/claims/{claim_id}/failure", json={"reason": "No decision."})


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
    assert run["summary"] is None
    assert len(run["claims"]) == 25

    client.post(f"/api/runs/{run_id}/finish")
    run = latest(client)
    assert run["status"] == "finished"
    assert run["finished_at"]
    assert run["seconds"] >= 0


def test_a_dispatch_takes_claims_in_progress_then_waiting_ones(client, dispatch):
    start(client, "CLM-1008")
    decide(client, "CLM-1009", "decline")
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


def test_a_summary_comes_from_the_records(client, dispatch):
    run_id = dispatch()
    decide(client, "CLM-1001", "approve", 420)
    client.post("/api/claims/CLM-1001/payment", json={"amount": 420})
    decide(client, "CLM-1002", "decline")
    decide(client, "CLM-1003", "decline")
    decide(client, "CLM-1004", "refer")
    decide(client, "CLM-1008", "approve", 2240)
    fail(client, "CLM-1005")
    fail(client, "CLM-1005")
    start(client, "CLM-1006")
    client.post(f"/api/runs/{run_id}/finish")
    summary = {
        "approved": 2,
        "declined": 2,
        "referred": 1,
        "awaiting_sign_off": [{"claim_id": "CLM-1008", "payout": 2240}],
        "needs_handler": ["CLM-1005"],
        "in_progress": ["CLM-1006"],
    }
    assert latest(client)["summary"] == summary

    signature = {"handler_id": "HND-01"}
    client.post("/api/claims/CLM-1008/sign-off", json=signature)
    client.post("/api/claims/CLM-1008/payment", json={"amount": 2240})
    assert latest(client)["summary"] == {**summary, "awaiting_sign_off": []}


def test_a_run_left_open_is_marked_as_stopped(client, dispatch):
    dispatch()
    client.post("/api/runs/stop")
    run = latest(client)
    assert run["status"] == "stopped"
    assert run["finished_at"] is None
    assert run["summary"]["approved"] == 0


def test_a_finished_run_is_not_marked_as_stopped(client, dispatch):
    client.post(f"/api/runs/{dispatch()}/finish")
    client.post("/api/runs/stop")
    assert latest(client)["status"] == "finished"


def test_the_latest_dispatch_is_shown(client, dispatch):
    first, second = dispatch(), dispatch()
    assert first < second
    assert latest(client)["run_id"] == second


def test_starting_a_dispatch(client, agent):
    response = client.post("/api/dispatches", json={"agents": 25})
    assert response.status_code == 202
    assert agent.asked == [("POST", "http://agent/dispatches", None)]
    assert agent.settings == {"agents": 25}
    assert latest(client) is None


def test_a_start_that_the_service_refuses(client, agent):
    agent.reply = httpx.Response(409, json={"detail": "One is running."})
    response = client.post("/api/dispatches", json={"agents": 3})
    assert response.status_code == 409
    assert response.json() == {"detail": "One is running."}


def test_a_start_without_the_service(client, agent):
    agent.running = False
    response = client.post("/api/dispatches", json={"agents": 3})
    assert response.status_code == 503
    assert "service isn't running" in response.json()["detail"]


@pytest.mark.parametrize("agents", [0, 26])
def test_how_many_agents_a_dispatch_can_have(client, agent, agents):
    new = {**SETTINGS, "agents": agents}
    assert client.post("/api/dispatches", json=new).status_code == 422
    assert client.post("/api/runs/dispatches", json=new).status_code == 422
    assert agent.asked == []


def test_a_run_that_was_never_started(client):
    missing = client.post("/api/runs/99/finish")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "There is no run 99."

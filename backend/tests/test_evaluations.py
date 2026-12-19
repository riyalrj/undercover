import json
from functools import partial

import pytest
from sqlalchemy import delete, insert

from backend.database import ROOT, answers, connect

SETTINGS = {
    "agents": 5,
    "claim_set": "evaluation",
    "tiny": False,
    "model": "openai/gpt-6-luna",
    "reasoning_effort": "low",
}
TINY = ["CLM-1104", "CLM-1106", "CLM-1110", "CLM-1112", "CLM-1114"]


@pytest.fixture
def evaluation(client):
    """Start the record of an evaluation, and return its id."""

    def start(**changes):
        response = client.post("/api/runs/evaluations", json={**SETTINGS, **changes})
        assert response.status_code == 201
        return response.json()["run_id"]

    return start


@pytest.fixture
def agent_on(client):
    """Play the agent's part on one copy."""

    def work(run_id, claim_id, decision=None, payout=0.0):
        claim_id = f"{claim_id}-E{run_id}"
        url = f"/api/claims/{claim_id}"
        spent = {"run_id": run_id, "seconds": 12, "cost": 0.003}
        tokens = {"input_tokens": 1, "output_tokens": 1}
        client.post(f"{url}/start", json={"thread_id": claim_id})
        client.post(f"{url}/work", json={**spent, **tokens})
        body = {
            "reason": f"Because of {claim_id}.",
            "policy_section": "3. Trip Delay",
            "decision": decision,
            "payout": payout,
        }
        if decision:
            return client.post(f"{url}/decision", json=body)
        return client.post(f"{url}/failure", json={"reason": "No decision."})

    return work


def get(client, run_id):
    return client.get(f"/api/evaluations/{run_id}").json()


def filed(name):
    claims = json.loads((ROOT / "data" / name).read_text("utf-8"))
    return {claim["claim_id"]: claim for claim in claims}


def test_no_evaluations_yet(client):
    assert client.get("/api/evaluations").json() == []
    missing = client.get("/api/evaluations/1")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "There is no evaluation 1."


def test_the_measures_match_ones_worked_out_by_hand(client, evaluation, agent_on):
    labels = {
        "CLM-1001": ("approve", 420),
        "CLM-1002": ("approve", 300),
        "CLM-1003": ("approve", 900),
        "CLM-1004": ("decline", 0),
        "CLM-1005": ("approve", 100),
        "CLM-1006": ("decline", 0),
    }
    with connect() as db:
        db.execute(delete(answers))
        rows = [
            {
                "claim_set": "evaluation",
                "claim_id": claim_id,
                "tiny": False,
                "decision": decision,
                "payout": payout,
            }
            for claim_id, (decision, payout) in labels.items()
        ]
        db.execute(insert(answers), rows)
    run_id = evaluation()
    work = partial(agent_on, run_id)
    work("CLM-1001", "approve", 420.5)  # right, as it is within a dollar
    work("CLM-1002", "approve", 250)  # a wrong amount
    work("CLM-1003", "decline")  # a wrongful decline
    work("CLM-1004", "approve", 1700)  # a wrongful approval, held for a sign-off
    work("CLM-1005", "refer")  # a needless referral
    work("CLM-1006")  # no decision, after two tries
    work("CLM-1006")
    assert get(client, run_id)["scores"] is None
    assert get(client, run_id)["claims"][5]["correct"] is None

    client.post(f"/api/runs/{run_id}/finish")
    result = get(client, run_id)
    assert result["scores"] == {
        "decision_accuracy": pytest.approx(2 / 6),
        "accuracy": pytest.approx(1 / 6),
        "cost_of_mistakes": 0.5 + 50 + 1500 + 1700 + 50 + 50,
        "straight_through_rate": pytest.approx(4 / 6),
        "model_cost_per_claim": pytest.approx(7 * 0.003 / 6),
        "seconds_per_claim": pytest.approx(7 * 12 / 6),
    }
    claims = result["claims"]
    marks = [claim["correct"] for claim in claims]
    assert marks == [True, False, False, False, False, False]
    costs = [claim["cost_of_mistake"] for claim in claims]
    assert costs == [0.5, 50, 1500, 1700, 50, 50]
    assert claims[1]["claim_id"] == f"CLM-1002-E{run_id}"
    assert claims[1]["copy_of"] == "CLM-1002"
    assert claims[1]["payout"] == 250
    assert claims[1]["handler_payout"] == 300
    assert claims[1]["reason"] == f"Because of CLM-1002-E{run_id}."
    assert claims[1]["cost"] == 0.003
    assert claims[1]["seconds"] == 12
    assert claims[5]["seconds"] == 24
    assert claims[5]["status"] == "needs_handler"


def test_the_settings_are_recorded_and_the_newest_comes_first(client, evaluation):
    first = evaluation()
    second = evaluation(claim_set="held_out", tiny=True, agents=1)
    newest, oldest = client.get("/api/evaluations").json()
    assert (newest["run_id"], oldest["run_id"]) == (second, first)
    assert SETTINGS.items() <= oldest.items()
    assert newest["claim_set"] == "held_out"
    assert newest["tiny"] is True
    assert newest["claims_in_total"] == 5
    assert oldest["claims_in_total"] == 25
    assert newest["claims_worked"] == 0
    assert "claims" not in newest


def test_the_tiny_claims_of_the_held_out_set(client, evaluation):
    run_id = evaluation(claim_set="held_out", tiny=True)
    claims = get(client, run_id)["claims"]
    assert [claim["copy_of"] for claim in claims] == TINY


@pytest.mark.parametrize(
    ("claim_set", "source"),
    [("evaluation", "claims.json"), ("held_out", "evals/held_out_claims.json")],
)
def test_a_copy_gives_nothing_of_the_answer_away(client, evaluation, claim_set, source):
    run_id = evaluation(claim_set=claim_set)
    originals = filed(source)
    for copy in client.get(f"/api/runs/{run_id}/claims").json():
        claim_id = copy["claim_id"]
        claim = client.get(f"/api/claims/{claim_id}").json()
        original = originals[claim.pop("copy_of")["claim_id"]]
        assert claim.pop("claim_id") == f"{original['claim_id']}-E{run_id}"
        assert (claim.pop("status"), claim.pop("failures")) == ("waiting", 0)
        for name in ("thread_id", "outcome", "sign_off", "payment"):
            assert claim.pop(name) is None
        assert claim == {name: original[name] for name in claim}
        assert client.get(f"/api/claims/{claim_id}/steps").json() == []
        assert copy["decision"] is None


def test_copies_stay_out_of_the_queue(client, evaluation):
    queue = client.get("/api/claims").json()
    evaluation()
    assert client.get("/api/claims").json() == queue
    assert client.get("/api/dispatches/latest").json() is None
    settings = {"agents": 3, "model": "m", "reasoning_effort": "low"}
    client.post("/api/runs/dispatches", json=settings)
    dispatch = client.get("/api/dispatches/latest").json()
    assert {claim["claim_id"] for claim in dispatch["claims"]} == {
        claim["claim_id"] for claim in queue
    }


def test_a_copy_cannot_be_signed_off(client, evaluation, agent_on):
    run_id = evaluation()
    claim_id = f"CLM-1008-E{run_id}"
    agent_on(run_id, "CLM-1008", "approve", 2240)
    signature = {"handler_id": "HND-01"}
    response = client.post(f"/api/claims/{claim_id}/sign-off", json=signature)
    assert response.status_code == 409
    assert "can't be signed off" in response.json()["detail"]
    claim = client.get(f"/api/claims/{claim_id}").json()
    assert claim["status"] == "awaiting_sign_off"


def test_what_a_stopped_evaluation_leaves(client, evaluation, agent_on):
    run_id = evaluation()
    left = f"CLM-1001-E{run_id}"
    client.post(f"/api/claims/{left}/start", json={"thread_id": "left behind"})
    agent_on(run_id, "CLM-1002", "decline")
    client.post("/api/claims/CLM-1001/start", json={"thread_id": "a real claim"})

    assert client.post("/api/runs/stop").json() == ["left behind"]
    assert client.post("/api/runs/stop").json() == []
    result = get(client, run_id)
    assert result["status"] == "stopped"
    assert result["scores"] is None
    assert result["claims_worked"] == 1
    assert client.get("/api/claims/CLM-1001").json()["thread_id"] == "a real claim"


def test_starting_an_evaluation(client, agent):
    wanted = {"agents": 25, "claim_set": "held_out", "tiny": True}
    assert client.post("/api/evaluations", json=wanted).status_code == 202
    assert agent.asked == [("POST", "http://agent/evaluations", None)]
    assert agent.settings == wanted
    assert client.get("/api/evaluations").json() == []


@pytest.mark.parametrize(
    "wrong", [{"agents": 26}, {"claim_set": "everything"}, {"tiny": None}]
)
def test_what_an_evaluation_needs(client, agent, wrong):
    wanted = {"agents": 3, "claim_set": "evaluation", "tiny": False, **wrong}
    assert client.post("/api/evaluations", json=wanted).status_code == 422
    assert agent.asked == []

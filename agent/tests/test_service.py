"""From a handler's sign-off to the payment, through the backend and the service."""

import pytest

from agent import api


def claim(claim_id="CLM-1008"):
    return api.get(f"/api/claims/{claim_id}")


def titles(claim_id="CLM-1008"):
    return [step["title"] for step in api.get(f"/api/claims/{claim_id}/steps")]


def sign_off(claim_id="CLM-1008"):
    return api.post(f"/api/claims/{claim_id}/sign-off", {"handler_id": "HND-02"})


@pytest.fixture
def held(work, script, decision):
    """A claim that the agent approved for more than the limit."""
    work(script(("read_claim", {}), decision("approve", 2240)), "CLM-1008")
    return claim()


def test_a_sign_off_is_paid(held, running_service, models, script, capsys):
    llm = script()
    models(llm)
    handler = sign_off()["sign_off"]

    paid = claim()
    assert paid["status"] == "decided"
    assert paid["payment"]["amount"] == 2240
    assert paid["sign_off"] == handler
    assert paid["thread_id"] == held["thread_id"]
    assert paid["outcome"] == held["outcome"]
    assert llm.seen == []
    assert capsys.readouterr().out == "CLM-1008: approved $2,240.00, paid\n"
    [*_, last] = api.get("/api/claims/CLM-1008/steps")
    assert last["title"] == "Paid $2,240.00"
    assert last["detail"] == f"After the sign-off by {handler['handler_name']}."


@pytest.mark.usefixtures("held")
def test_asking_twice_pays_once(running_service, models, script):
    models(script(), script())
    sign_off()
    paid = claim()
    assert running_service.post("/claims/CLM-1008/resume").status_code == 202
    assert claim() == paid
    assert titles().count("Paid $2,240.00") == 1


@pytest.mark.usefixtures("held")
def test_only_a_signed_off_claim_is_picked_up(running_service):
    before = claim()
    running_service.post("/claims/CLM-1008/resume")
    assert claim() == before
    running_service.post("/claims/CLM-1001/resume")
    assert claim("CLM-1001")["status"] == "waiting"

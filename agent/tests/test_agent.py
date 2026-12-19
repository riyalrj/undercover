"""How the claim agent works one claim, from its first step to the payment."""

import json

import httpx
import pytest

from agent import api
from agent.tests import dashboard


def claim(claim_id="CLM-1001"):
    return dashboard.get(f"/api/claims/{claim_id}")


def titles(claim_id="CLM-1001"):
    return [step["title"] for step in dashboard.get(f"/api/claims/{claim_id}/steps")]


def tool_results(llm):
    return [m.text for m in llm.seen[-1] if m.type == "tool"]


def test_a_small_approval_is_paid_straight_away(work, script, decision):
    llm = script(
        ("read_claim", {}),
        ("read_policy", {}),
        ("read_claim_history", {}),
        decision("approve", 420),
    )
    assert work(llm) == "CLM-1001: approved $420.00, paid"

    assert claim()["status"] == "decided"
    assert claim()["outcome"]["payout"] == 420
    assert claim()["payment"]["amount"] == 420
    assert len(llm.seen) == 4
    assert titles() == [
        "Read the claim",
        "Read the claim: result",
        "Read the policy",
        "Read the policy: result",
        "Read the claim history",
        "Read the claim history: result",
        "Record the decision",
        "Record the decision: result",
        "Paid $420.00",
    ]


def test_a_large_approval_waits_for_a_sign_off(work, script, decision, checkpointer):
    llm = script(decision("approve", 2240))
    assert work(llm, "CLM-1008") == (
        "CLM-1008: approved $2,240.00, waiting for sign-off"
    )
    held = claim("CLM-1008")
    assert held["status"] == "awaiting_sign_off"
    assert held["payment"] is None
    assert titles("CLM-1008")[-1] == "Record the decision: result"

    thread = {"configurable": {"thread_id": held["thread_id"]}}
    saved = checkpointer.get_tuple(thread)
    [(_, channel, [pause])] = saved.pending_writes
    assert channel == "__interrupt__"
    assert pause.value == {"claim_id": "CLM-1008", "payout": 2240}
    assert "branch:to:approval" in saved.checkpoint["channel_values"]


@pytest.mark.parametrize(
    ("choice", "ending"), [("decline", "declined"), ("refer", "referred")]
)
def test_nothing_else_is_paid(work, script, decision, choice, ending):
    assert work(script(decision(choice, 0))) == f"CLM-1001: {ending}"
    assert claim()["status"] == "decided"
    assert claim()["payment"] is None


def test_a_refused_decision_can_be_corrected(work, script, decision):
    llm = script(decision("decline", 50), decision("decline", 0))
    assert work(llm) == "CLM-1001: declined"
    [refused] = tool_results(llm)
    assert "Others need 0" in refused


def test_arguments_that_do_not_fit_can_be_corrected(work, script, decision):
    llm = script(decision("approve", "lots"), decision("decline", 0))
    assert work(llm) == "CLM-1001: declined"
    [refused] = tool_results(llm)
    assert "should be a valid number" in refused


@pytest.mark.parametrize("second", [420, 900])
def test_two_decisions_in_one_turn_record_the_first(work, script, decision, second):
    llm = script([decision("approve", 420), decision("approve", second)])
    assert work(llm) == "CLM-1001: approved $420.00, paid"
    assert claim()["payment"]["amount"] == 420


def test_the_system_prompt_comes_from_the_backend(work, script):
    llm = script("Nothing to do.")
    work(llm)
    prompt = llm.seen[0][0].text
    assert prompt == api.get("/api/configuration")["instructions"]
    assert prompt.startswith("# Working a claim")


def test_the_tools_read_the_records(work, script):
    llm = script(
        ("read_claim", {}), ("read_policy", {}), ("read_claim_history", {}), "Done."
    )
    work(llm, "CLM-1002")
    found, policy, history = tool_results(llm)
    assert "Northwind Airlines" in found
    assert "UnderCover Premium" in policy
    assert "CLM-0907" in history
    assert "@example.com" not in found + policy + history


def test_the_agent_looks_up_sections(work, script):
    llm = script(
        ("read_manual", {"sections": [7, 9]}),
        ("read_wording", {"sections": [3]}),
        "Done.",
    )
    work(llm)
    manual, wording = tool_results(llm)
    assert "**Wild animals.**" in manual
    assert "third claim within any 12 month period" in manual
    assert wording.startswith("## 3. Trip Delay")
    assert titles()[:5] == [
        "Read the claims manual",
        "Read the claims manual: 7. Interpretation notes; 9. Repeat claims",
        "Read the policy wording",
        "Read the policy wording: 3. Trip Delay",
        "Message",
    ]


def test_a_missing_section_is_explained(work, script):
    llm = script(("read_manual", {"sections": [99, 9]}), "Done.")
    work(llm)
    [manual] = tool_results(llm)
    assert manual.startswith("The claims manual has sections 1 to 14.")
    assert "## 9. Repeat claims" in manual


def bag(quantity):
    item = {"description": "Jackets", "amount": 440, "quantity": quantity}
    lines = [{**item, "kind": "item", "nights": 0, "hours": 0}]
    return {"benefit": "baggage", "lines": lines, "paid_by_others": 0}


def test_the_agent_works_out_a_payout(work, script, decision):
    llm = script(
        ("work_out_payout", bag(0)),
        ("work_out_payout", bag(2)),
        decision("approve", 200),
    )
    assert work(llm, "CLM-1007") == "CLM-1007: approved $200.00, paid"
    refused, worked_out = tool_results(llm)
    assert "greater than or equal to 1" in refused
    assert json.loads(worked_out)["payout"] == 200
    steps = dashboard.get("/api/claims/CLM-1007/steps")
    assert steps[3]["title"] == "Work out the payout: result"
    assert json.loads(steps[3]["detail"])["calculation"] == [
        {"step": "Jackets, limited to $300.00", "amount": 300},
        {"step": "Less the deductible", "amount": -100},
    ]


def test_a_backend_error_is_raised(monkeypatch):
    broken = httpx.MockTransport(lambda _: httpx.Response(500))
    monkeypatch.setattr(
        api, "client", lambda: httpx.Client(base_url="http://test", transport=broken)
    )
    with pytest.raises(httpx.HTTPStatusError):
        api.get("/api/claims/CLM-1001")

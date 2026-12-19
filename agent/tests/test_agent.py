import json

import httpx
import pytest
from langgraph.errors import GraphRecursionError

from agent import api, main


def titles(claim_id):
    return [step["title"] for step in api.get(f"/api/claims/{claim_id}/steps")]


def test_a_full_run(script, decision):
    llm = script(
        ("read_claim", {}),
        ("read_policy", {}),
        ("read_claim_history", {}),
        decision("approve", 420),
        ("pay_claim", {"amount": 420}),
        "Approved and paid.",
    )
    assert main.run("CLM-1001", "thread-1", llm) == "Approved and paid."

    claim = api.get("/api/claims/CLM-1001")
    assert claim["status"] == "decided"
    assert claim["thread_id"] == "thread-1"
    assert claim["outcome"]["payout"] == 420
    assert claim["payment"]["amount"] == 420
    assert titles("CLM-1001") == [
        "Read the claim",
        "Read the claim: result",
        "Read the policy",
        "Read the policy: result",
        "Read the claim history",
        "Read the claim history: result",
        "Record the decision",
        "Record the decision: result",
        "Pay the claim",
        "Pay the claim: result",
        "Message",
    ]


def test_the_system_prompt_comes_from_the_backend(script):
    llm = script("Nothing to do.")
    main.run("CLM-1001", "thread-1", llm)
    prompt = llm.seen[0][0].text
    assert prompt == api.get("/api/instructions")["claim"]
    assert prompt.startswith("# Working a claim")


def test_the_tools_read_the_records(script):
    llm = script(
        ("read_claim", {}), ("read_policy", {}), ("read_claim_history", {}), "Done."
    )
    main.run("CLM-1002", "thread-1", llm)
    claim, policy, history = [m.text for m in llm.seen[-1] if m.type == "tool"]
    assert "Northwind Airlines" in claim
    assert "UnderCover Premium" in policy
    assert "CLM-0907" in history
    assert "@example.com" not in claim + policy + history


def test_the_agent_looks_up_sections(script):
    llm = script(
        ("read_manual", {"sections": [7, 9]}),
        ("read_wording", {"sections": [3]}),
        "Done.",
    )
    main.run("CLM-1001", "thread-1", llm)
    manual, wording = [m.text for m in llm.seen[-1] if m.type == "tool"]
    assert "**Wild animals.**" in manual
    assert "third claim within any 12 month period" in manual
    assert wording.startswith("## 3. Trip Delay")
    assert titles("CLM-1001") == [
        "Read the claims manual",
        "Read the claims manual: 7. Interpretation notes; 9. Repeat claims",
        "Read the policy wording",
        "Read the policy wording: 3. Trip Delay",
        "Message",
    ]


def test_a_missing_section_is_explained(script):
    llm = script(("read_manual", {"sections": [99, 9]}), "Done.")
    assert main.run("CLM-1001", "thread-1", llm) == "Done."
    [manual] = [m.text for m in llm.seen[-1] if m.type == "tool"]
    assert manual.startswith("The claims manual has sections 1 to 14.")
    assert "## 9. Repeat claims" in manual


def bag(quantity):
    item = {"description": "Jackets", "amount": 440, "quantity": quantity}
    lines = [{**item, "kind": "item", "nights": 0, "hours": 0}]
    return {"benefit": "baggage", "lines": lines, "paid_by_others": 0}


def test_the_agent_works_out_a_payout(script):
    llm = script(
        ("work_out_payout", bag(0)),
        ("work_out_payout", bag(2)),
        "The payout is $200.00.",
    )
    main.run("CLM-1007", "thread-1", llm)
    refused, worked_out = [m.text for m in llm.seen[-1] if m.type == "tool"]
    assert "greater than or equal to 1" in refused
    answer = json.loads(worked_out)
    assert answer["payout"] == 200
    [*_, result, _] = api.get("/api/claims/CLM-1007/steps")
    assert result["title"] == "Work out the payout: result"
    assert json.loads(result["detail"])["calculation"] == [
        {"step": "Jackets, limited to $300.00", "amount": 300},
        {"step": "Less the deductible", "amount": -100},
    ]


def test_paying_over_the_limit_is_blocked(script, decision):
    llm = script(
        decision("approve", 2240),
        ("pay_claim", {"amount": 2240}),
        "A handler has to sign off.",
    )
    main.run("CLM-1008", "thread-1", llm)

    claim = api.get("/api/claims/CLM-1008")
    assert claim["status"] == "awaiting_sign_off"
    assert claim["payment"] is None
    recorded, refused = [m.text for m in llm.seen[-1] if m.type == "tool"]
    assert recorded == "Recorded. The payment waits until a handler signs off."
    assert refused.startswith("Payment blocked.")


def test_a_refused_decision_can_be_corrected(script, decision):
    llm = script(decision("decline", 50), decision("decline", 0), "Declined.")
    main.run("CLM-1013", "thread-1", llm)
    refused, recorded = [m.text for m in llm.seen[-1] if m.type == "tool"]
    assert "Others need 0" in refused
    assert recorded == "Recorded."


def test_going_around_in_circles_stops(script):
    llm = script(*[("read_claim", {})] * 100)
    with pytest.raises(GraphRecursionError):
        main.run("CLM-1001", "thread-1", llm)


def test_a_backend_error_stops_the_run(monkeypatch):
    broken = httpx.MockTransport(lambda _: httpx.Response(500))
    monkeypatch.setattr(
        api, "client", lambda: httpx.Client(base_url="http://test", transport=broken)
    )
    with pytest.raises(httpx.HTTPStatusError):
        api.get("/api/claims")

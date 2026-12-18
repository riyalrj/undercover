"""What happens to a claim when something goes wrong."""

import pytest
from langchain_core.exceptions import ModelAuthenticationError

from agent import api, main

SLOW = TimeoutError("no reply")


@pytest.fixture
def work(monkeypatch):
    """Work a claim with a stub model and return the line about it."""

    def run(llm, claim_id="CLM-1001"):
        monkeypatch.setattr(main, "model", lambda: llm)
        return main.work(claim_id)

    return run


def claim(claim_id="CLM-1001"):
    return api.get(f"/api/claims/{claim_id}")


def steps(claim_id="CLM-1001"):
    return [step["title"] for step in api.get(f"/api/claims/{claim_id}/steps")]


def test_a_slow_model_is_tried_again(work, script, decision):
    llm = script(SLOW, SLOW, decision("decline", 0), SLOW, "Declined.")
    assert work(llm) == "CLM-1001: declined"
    assert claim()["failures"] == 0


@pytest.mark.parametrize(
    ("replies", "problem"),
    [
        ([SLOW] * 5, "TimeoutError: no reply"),
        ([("read_claim", {})] * 100, "GraphRecursionError: Recursion limit of 40"),
        (["I'm not sure."], "It finished without a decision."),
    ],
)
def test_a_failed_claim_goes_back_in_the_queue(work, script, replies, problem):
    line = work(script(*replies))
    assert line.startswith(f"CLM-1001: failed, back in the queue. {problem}")
    assert claim()["status"] == "waiting"
    assert claim()["failures"] == 1
    assert steps()[-1] == "Couldn't finish, so back in the queue"


def test_a_second_failure_leaves_it_for_a_handler(work, script, decision):
    work(script(("read_claim", {}), *[SLOW] * 5))
    line = work(script(("read_policy", {}), *[SLOW] * 5))
    assert line == "CLM-1001: failed, left for a handler. TimeoutError: no reply"
    assert claim()["status"] == "needs_handler"
    assert claim()["outcome"] is None
    assert [title for title in steps() if not title.endswith("result")] == [
        "Read the claim",
        "Couldn't finish, so back in the queue",
        "Trying again",
        "Read the policy",
        "Couldn't finish, so left for a handler",
    ]
    assert work(script(decision("decline", 0), "Done.")) == "CLM-1001: declined"


def test_an_error_that_will_not_go_away_is_not_tried_again(work, script):
    llm = script(ModelAuthenticationError("bad key"), "Not reached.")
    assert "ModelAuthenticationError: bad key" in work(llm)
    assert len(llm.seen) == 1


def test_a_long_error_is_shortened(work, script):
    line = work(script(*[ValueError("Daily limit reached. " + "detail " * 99)] * 5))
    assert "ValueError: Daily limit reached." in line
    assert len(line) < 300


def test_an_unpaid_approval_is_paid_once(work, script, decision):
    assert work(script(decision("approve", 420), *[SLOW] * 5)) == (
        "CLM-1001: approved $420.00, paid"
    )
    assert claim()["status"] == "decided"
    assert claim()["payment"]["amount"] == 420
    assert claim()["failures"] == 0
    assert steps()[-1] == "Paid automatically"
    with pytest.raises(api.Refused, match="already been paid"):
        api.post("/api/claims/CLM-1001/payment", {"amount": 420})


def test_a_large_approval_still_waits_for_sign_off(work, script, decision):
    assert work(script(decision("approve", 2240), *[SLOW] * 5)) == (
        "CLM-1001: approved $2,240.00, waiting for sign-off"
    )
    assert claim()["status"] == "awaiting_sign_off"
    assert claim()["payment"] is None

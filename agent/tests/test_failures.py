"""What happens to a claim when something goes wrong."""

import pytest
from langchain_core.exceptions import ModelAuthenticationError, ModelRateLimitError

from agent.tests import dashboard

BAD_REPLY = ValueError("not JSON")


def claim(claim_id="CLM-1001"):
    return dashboard.get(f"/api/claims/{claim_id}")


def steps(claim_id="CLM-1001"):
    return [step["title"] for step in dashboard.get(f"/api/claims/{claim_id}/steps")]


def test_a_bad_reply_is_tried_again(work, script, decision):
    llm = script(BAD_REPLY, BAD_REPLY, decision("decline", 0))
    assert work(llm) == "CLM-1001: declined"
    assert len(llm.seen) == 3
    assert claim()["failures"] == 0


@pytest.mark.parametrize(
    ("replies", "problem"),
    [
        ([BAD_REPLY] * 5, "ValueError: not JSON"),
        ([("read_claim", {})] * 100, "OutOfCalls: No decision after 30 calls"),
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
    work(script(("read_claim", {}), *[BAD_REPLY] * 5))
    line = work(script(("read_policy", {}), *[BAD_REPLY] * 5))
    assert line == "CLM-1001: failed, left for a handler. ValueError: not JSON"
    assert claim()["status"] == "needs_handler"
    assert claim()["outcome"] is None
    assert [title for title in steps() if not title.endswith("result")] == [
        "Read the claim",
        "Couldn't finish, so back in the queue",
        "Trying again",
        "Read the policy",
        "Couldn't finish, so left for a handler",
    ]
    assert work(script(decision("decline", 0))) == "CLM-1001: declined"


def test_going_around_in_circles_is_stopped_after_30_calls(work, script):
    llm = script(*[("read_claim", {})] * 100)
    work(llm)
    assert len(llm.seen) == 30


def test_a_second_try_starts_afresh(work, script, decision):
    work(script(("read_claim", {}), *[BAD_REPLY] * 5))
    first = claim()["thread_id"]
    llm = script(decision("decline", 0))
    work(llm)
    assert [m.type for m in llm.seen[0]] == ["system", "human"]
    assert claim()["thread_id"] != first


def test_an_error_that_will_not_go_away_is_not_tried_again(work, script):
    llm = script(ModelAuthenticationError("bad key"), "Not reached.")
    assert "ModelAuthenticationError: bad key" in work(llm)
    assert len(llm.seen) == 1


def test_a_busy_model_leaves_the_claim_in_progress(work, script):
    llm = script(("read_claim", {}), ModelRateLimitError("429"), "Not reached.")
    with pytest.raises(ModelRateLimitError):
        work(llm)
    assert len(llm.seen) == 2
    assert claim()["status"] == "in_progress"
    assert claim()["failures"] == 0


def test_a_long_error_is_shortened(work, script):
    line = work(script(*[ValueError("Daily limit reached. " + "detail " * 99)] * 5))
    assert "ValueError: Daily limit reached." in line
    assert len(line) < 300

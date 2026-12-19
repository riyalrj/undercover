"""What happens next to the work of an agent that was stopped.

KeyboardInterrupt stands in for a crash, as no code in the agent catches it.
"""

import httpx
import pytest

from agent import api, dispatcher
from agent.tests import dashboard

STOP = KeyboardInterrupt()


@pytest.fixture
def stopped(work):
    """Work a claim until something stops the agent."""

    def until_stopped(llm, claim_id="CLM-1001"):
        with pytest.raises(KeyboardInterrupt):
            work(llm, claim_id)

    return until_stopped


@pytest.fixture
def fail_once(monkeypatch):
    """Raise an error the next time the agent makes a request like this one."""

    def set_up(ending, error, *, after=False):
        request = api.request

        def fail(method, path, body=None):
            if not path.endswith(ending):
                return request(method, path, body)
            monkeypatch.setattr(api, "request", request)
            if after:
                request(method, path, body)
            raise error

        monkeypatch.setattr(api, "request", fail)

    return set_up


def claim(claim_id="CLM-1001"):
    return dashboard.get(f"/api/claims/{claim_id}")


def steps(claim_id="CLM-1001"):
    return dashboard.get(f"/api/claims/{claim_id}/steps")


def titles():
    return [step["title"] for step in steps()]


def sign_off(claim_id):
    dashboard.post(f"/api/claims/{claim_id}/sign-off", {})


def test_a_claim_carries_on_from_its_last_step(stopped, team, script, decision):
    stopped(script(("read_claim", {}), ("read_policy", {}), STOP))
    before = claim()
    assert before["status"] == "in_progress"

    llm = script(decision("approve", 420))
    team({"CLM-1001": llm})
    dispatcher.dispatch(3)
    assert claim()["payment"]["amount"] == 420
    assert claim()["thread_id"] == before["thread_id"]
    assert claim()["failures"] == 0
    [conversation] = llm.seen
    assert [m.type for m in conversation] == [
        *["system", "human"],
        *["ai", "tool"] * 2,
    ]
    assert titles() == [
        "Read the claim",
        "Read the claim: result",
        "Read the policy",
        "Read the policy: result",
        "Record the decision",
        "Record the decision: result",
        "Paid $420.00",
    ]


def test_a_claim_stopped_before_its_first_step_starts_there(work, script, decision):
    dashboard.post("/api/claims/CLM-1001/start", {"thread_id": "a run that died"})
    llm = script(decision("decline", 0))
    assert work(llm) == "CLM-1001: declined"
    assert [m.type for m in llm.seen[0]] == ["system", "human"]
    assert claim()["thread_id"] == "a run that died"
    assert claim()["failures"] == 0


@pytest.fixture
def approve_until(stopped, fail_once, script, decision):
    """Approve a claim, but stop the agent around this request."""

    def work_claim(claim_id, payout, ending, *, after):
        fail_once(ending, STOP, after=after)
        stopped(script(decision("approve", payout)), claim_id)

    return work_claim


@pytest.mark.parametrize(
    ("ending", "after"), [("/decision", True), ("/payment", False)]
)
def test_a_claim_stopped_before_its_payment_is_paid_once(
    approve_until, team, only, ending, after
):
    approve_until("CLM-1001", 420, ending, after=after)
    assert claim()["status"] == "in_progress"
    assert claim()["payment"] is None

    only("CLM-1001")
    team()
    dispatcher.dispatch(1)
    assert claim()["payment"]["amount"] == 420
    assert titles().count("Paid $420.00") == 1
    assert claim()["failures"] == 0


def test_a_claim_stopped_just_after_its_payment_is_left_alone(
    approve_until, team, only
):
    approve_until("CLM-1001", 420, "/payment", after=True)
    paid = claim()
    assert paid["payment"]["amount"] == 420

    only("CLM-1001")
    team()
    dispatcher.dispatch(1)
    assert claim() == paid
    assert dashboard.get("/api/dispatches/latest")["claims"] == []


def test_a_claim_signed_off_while_the_agent_was_away(work, team, script, decision):
    work(script(decision("approve", 2240)), "CLM-1008")
    sign_off("CLM-1008")
    assert claim("CLM-1008")["payment"] is None

    team()
    dispatcher.dispatch(3)
    assert claim("CLM-1008")["payment"]["amount"] == 2240
    first, *_ = dashboard.get("/api/dispatches/latest")["claims"]
    assert first["claim_id"] == "CLM-1008"


def test_a_claim_stopped_before_it_paused_can_still_be_signed_off(
    approve_until, work, script
):
    approve_until("CLM-1008", 2240, "/decision", after=True)
    sign_off("CLM-1008")
    assert work(script(), "CLM-1008") == "CLM-1008: approved $2,240.00, paid"


def test_a_payment_that_fails_is_made_the_next_time(work, fail_once, script, decision):
    fail_once("/payment", httpx.ConnectError("Connection refused"))
    assert work(script(decision("approve", 420))) == (
        "CLM-1001: approved $420.00, not paid yet. ConnectError: Connection refused"
    )
    assert claim()["status"] == "in_progress"
    assert claim()["failures"] == 0
    assert work(script()) == "CLM-1001: approved $420.00, paid"


def test_a_signed_off_payment_that_fails_is_made_the_next_time(
    work, fail_once, script, decision
):
    work(script(decision("approve", 2240)), "CLM-1008")
    sign_off("CLM-1008")
    fail_once("/payment", httpx.ConnectError("Connection refused"))
    report = work(script(), "CLM-1008")
    assert report.startswith("CLM-1008: approved $2,240.00, not paid yet.")

    assert work(script(), "CLM-1008") == "CLM-1008: approved $2,240.00, paid"
    [paid] = [s for s in steps("CLM-1008") if s["title"] == "Paid $2,240.00"]
    assert paid["detail"] == "After the sign-off by Dana Whitfield."


def test_naming_a_claim_leaves_the_others_alone(stopped, work, script, decision):
    stopped(script(("read_claim", {}), STOP))
    assert work(script(decision("refer", 0)), "CLM-1002") == "CLM-1002: referred"
    assert claim()["status"] == "in_progress"


def test_a_claim_that_failed_is_not_carried_on(work, script, decision):
    work(script(("read_claim", {}), "I'm not sure."))
    failed = claim()["thread_id"]
    llm = script(decision("decline", 0))
    assert work(llm) == "CLM-1001: declined"
    assert [m.type for m in llm.seen[0]] == ["system", "human"]
    assert claim()["thread_id"] != failed

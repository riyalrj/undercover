"""What the next run does with the work of one that was stopped.

KeyboardInterrupt stands in for a crash, as no code in the agent catches it.
"""

import sys

import httpx
import pytest

from agent import __main__ as command
from agent import api

STOP = KeyboardInterrupt()


@pytest.fixture
def agent(monkeypatch, capsys, models):
    """Run the command with these models, and return the lines it prints."""

    def command_line(arguments, *llms):
        models(*llms)
        monkeypatch.setattr(sys, "argv", ["agent", *arguments.split()])
        command.main()
        return capsys.readouterr().out.splitlines()

    return command_line


@pytest.fixture
def stopped(agent, capsys):
    """Run the command until something stops it."""

    def command_line(arguments, *llms):
        with pytest.raises(KeyboardInterrupt):
            agent(arguments, *llms)
        capsys.readouterr()

    return command_line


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
    return api.get(f"/api/claims/{claim_id}")


def steps(claim_id="CLM-1001"):
    return api.get(f"/api/claims/{claim_id}/steps")


def titles():
    return [step["title"] for step in steps()]


def latest_run():
    return api.get("/api/runs/latest")


def hand_over(claim_id):
    return "work_claim", {"claim_id": claim_id}


def test_a_claim_carries_on_from_its_last_step(agent, stopped, script, decision):
    stopped("CLM-1001", script(("read_claim", {}), ("read_policy", {}), STOP))
    before = claim()
    assert before["status"] == "in_progress"

    llm = script(decision("approve", 420))
    assert agent("CLM-1001", llm) == ["CLM-1001: approved $420.00, paid"]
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


def test_a_claim_stopped_before_its_first_step_starts_there(agent, script, decision):
    api.post("/api/claims/CLM-1001/start", {"thread_id": "a run that died"})
    llm = script(decision("decline", 0))
    assert agent("CLM-1001", llm) == ["CLM-1001: declined"]
    assert [m.type for m in llm.seen[0]] == ["system", "human"]
    assert claim()["thread_id"] == "a run that died"
    assert claim()["failures"] == 0


@pytest.fixture
def approve_until(stopped, fail_once, script, decision):
    """Approve a claim, but stop the agent around this request."""

    def command_line(claim_id, payout, ending, *, after):
        fail_once(ending, STOP, after=after)
        stopped(claim_id, script(decision("approve", payout)))

    return command_line


@pytest.mark.parametrize(
    ("ending", "after"), [("/decision", True), ("/payment", False)]
)
def test_a_claim_stopped_before_its_payment_is_paid_once(
    agent, approve_until, script, ending, after
):
    approve_until("CLM-1001", 420, ending, after=after)
    assert claim()["status"] == "in_progress"
    assert claim()["payment"] is None

    queue = script("Done.", "Done.")
    assert agent("", script(), queue)[0] == "CLM-1001: approved $420.00, paid"
    assert titles().count("Paid $420.00") == 1
    assert claim()["failures"] == 0


def test_a_claim_stopped_just_after_its_payment_is_left_alone(
    agent, approve_until, script
):
    approve_until("CLM-1001", 420, "/payment", after=True)
    paid = claim()
    assert paid["payment"]["amount"] == 420

    assert agent("", script("Done.", "Done.")) == ["Done."]
    assert claim() == paid


def sign_off(claim_id):
    api.post(f"/api/claims/{claim_id}/sign-off", {"handler_id": "HND-01"})


def test_a_claim_signed_off_while_the_agent_was_away(agent, script, decision):
    agent("CLM-1008", script(decision("approve", 2240)))
    sign_off("CLM-1008")
    assert claim("CLM-1008")["payment"] is None

    queue = script(hand_over("CLM-1001"), "Worked one claim.")
    assert agent("--max-claims 1", script(), queue, script(decision("decline", 0))) == [
        "CLM-1008: approved $2,240.00, paid",
        "CLM-1001: declined",
        "Worked one claim.",
    ]


def test_a_claim_stopped_before_it_paused_can_still_be_signed_off(
    agent, approve_until, script
):
    approve_until("CLM-1008", 2240, "/decision", after=True)
    sign_off("CLM-1008")
    queue = script("Done.", "Done.")
    assert agent("", script(), queue)[0] == "CLM-1008: approved $2,240.00, paid"


def test_a_payment_that_fails_is_made_by_the_next_run(
    agent, fail_once, script, decision
):
    fail_once("/payment", httpx.ConnectError("Connection refused"))
    assert agent("CLM-1001", script(decision("approve", 420))) == [
        "CLM-1001: approved $420.00, not paid yet. ConnectError: Connection refused"
    ]
    assert claim()["status"] == "in_progress"
    assert claim()["failures"] == 0
    assert agent("", script(), script("Done.", "Done."))[0] == (
        "CLM-1001: approved $420.00, paid"
    )


def test_a_signed_off_payment_that_fails_is_made_by_the_next_run(
    agent, fail_once, script, decision
):
    agent("CLM-1008", script(decision("approve", 2240)))
    sign_off("CLM-1008")
    fail_once("/payment", httpx.ConnectError("Connection refused"))
    [report] = agent("CLM-1008", script())
    assert report.startswith("CLM-1008: approved $2,240.00, not paid yet.")

    assert agent("CLM-1008", script()) == ["CLM-1008: approved $2,240.00, paid"]
    [paid] = [s for s in steps("CLM-1008") if s["title"] == "Paid $2,240.00"]
    assert paid["detail"] == "After the sign-off by Dana Whitfield."


def test_naming_a_claim_leaves_the_others_alone(agent, stopped, script, decision):
    stopped("CLM-1001", script(("read_claim", {}), STOP))
    assert agent("CLM-1002", script(decision("refer", 0))) == ["CLM-1002: referred"]
    assert claim()["status"] == "in_progress"


def test_a_stopped_run_is_finished_by_the_next(agent, stopped, script, decision):
    queue = script(hand_over("CLM-1001"), hand_over("CLM-1002"))
    stopped("--max-claims 3", queue, script(decision("decline", 0)), script(STOP))
    run = latest_run()
    assert run["finished_at"] is None

    queue = script(hand_over("CLM-1003"), "Worked one claim.")
    assert agent(
        "--max-claims 1",
        script(decision("refer", 0)),
        queue,
        script(decision("decline", 0)),
    ) == ["CLM-1002: referred", "CLM-1003: declined", "Worked one claim."]

    assert latest_run()["run_id"] == run["run_id"] + 1
    assert latest_run()["summary"] == "Worked one claim."


def test_what_a_stopped_run_is_closed_with(agent, stopped, script, decision):
    for claim_id in [each["claim_id"] for each in api.get("/api/claims")][1:]:
        agent(claim_id, script(decision("decline", 0)))
    stopped("", script(hand_over("CLM-1001")), script(("read_claim", {}), STOP))

    assert agent("", script(decision("refer", 0))) == [
        "CLM-1001: referred",
        "No claims are waiting.",
    ]
    assert latest_run()["finished_at"]
    assert latest_run()["summary"] == (
        "This run was stopped before it finished. "
        "The next run carried on with its work. CLM-1001: referred."
    )


def test_a_run_stopped_between_claims_is_closed(agent, stopped, script):
    stopped("--max-claims 1", script(STOP))
    run = latest_run()
    agent("--max-claims 1", script("Done.", "Done."))
    assert run["summary"] is None
    assert latest_run()["run_id"] == run["run_id"] + 1


def test_a_claim_that_failed_is_not_carried_on(agent, script, decision):
    agent("CLM-1001", script(("read_claim", {}), "I'm not sure."))
    failed = claim()["thread_id"]
    llm = script(decision("decline", 0))
    assert agent("CLM-1001", llm) == ["CLM-1001: declined"]
    assert [m.type for m in llm.seen[0]] == ["system", "human"]
    assert claim()["thread_id"] != failed

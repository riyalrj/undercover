"""What a round does when a handler stops it, and when it reaches its limit."""

import pytest
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.messages import AIMessage

from agent.tests import dashboard
from agent.tests.improving import (
    EVALUATE,
    READ,
    answer,
    change,
    latest,
    recipe,
    set_up,
    start,
    stop,
    versions,
    wait,
)
from backend.tests.playing import keep_few

pytestmark = pytest.mark.usefixtures("running_service")


def settings(**changes):
    """Change the settings for the rounds that start after this."""
    now = dashboard.get("/api/settings")
    dashboard.put("/api/settings", {**now, **changes})


def stopping(llm, *, after):
    """Have a handler stop the round during one of the improver's model calls."""

    def replies(given):
        for number, reply in enumerate(given, start=1):
            if number == after:
                stop()
            yield reply

    llm.replies = replies(llm.replies)
    return llm


def a_dispatch_works():
    """Check that the agent takes on a dispatch, and has let go of the round."""
    dashboard.post("/api/dispatches", {"agents": 1})
    wait()
    assert dashboard.get("/api/dispatches/latest")["status"] == "finished"


@pytest.mark.parametrize("reply", [READ, change(), "Done.", ModelRateLimitError("429")])
def test_stopped_while_the_improver_works(monkeypatch, script, only, reply):
    only("CLM-1001")
    keep_few(1, 1)
    llm = stopping(script(READ, reply, "Not reached."), after=2)
    set_up(monkeypatch, llm)
    stopped = start()
    assert len(llm.seen) == 2
    assert (stopped["stage"], stopped["stopped_by"]) == ("stopped", "Dana Whitfield")
    assert (stopped["proposal"], stopped["problem"]) == (None, None)
    assert versions() == ["current"]
    a_dispatch_works()


def test_the_model_call_in_hand_is_still_paid_for(monkeypatch, script):
    keep_few(1, 1)
    usage = {"token_usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.07}}
    llm = script(AIMessage("Done.", response_metadata=usage))
    set_up(monkeypatch, stopping(llm, after=1))
    assert start()["cost"] == pytest.approx(0.07 + 3 * 0.00003)


def test_stopped_during_an_evaluation(monkeypatch, script, only):
    only("CLM-1001")
    keep_few(3, 1)
    settings(agents=1)
    llm = script(change(), EVALUATE, "Not reached.")
    agents = set_up(monkeypatch, llm)
    start()
    agents.seen.clear()
    agents.before = lambda _: stop()
    stopped = answer()
    # The claim in hand was the first of three, and the improver isn't called again.
    assert len(agents.seen) == 1
    assert len(llm.seen) == 2
    assert stopped["stage"] == "stopped"
    assert stopped["why"] == "The round was stopped before its verdict."
    assert versions() == ["current", "rolled_back"]
    run = dashboard.get("/api/evaluations")[0]
    assert (run["version"], run["status"], run["scores"]) == (2, "stopped", None)
    agents.before = lambda _: None
    a_dispatch_works()


@pytest.mark.parametrize("error", [ModelRateLimitError("429"), ValueError("not JSON")])
def test_no_call_is_made_again_after_a_stop(monkeypatch, script, error):
    """The dispatcher waits for a busy model, and the claim agent for a bad reply."""
    keep_few(1, 1)
    agents = set_up(monkeypatch, script("Not reached."))

    def stop_and_fail(_):
        stop()
        raise error

    agents.before = stop_and_fail
    assert start()["stage"] == "stopped"
    assert len(agents.seen) == 1


def test_stopped_after_the_verdict(monkeypatch, script):
    keep_few(1, 1)
    llm = script(change(), EVALUATE, recipe())
    set_up(monkeypatch, stopping(llm, after=3))
    start()
    stopped = answer()
    assert (stopped["stage"], stopped["kept"]) == ("stopped", True)
    assert versions() == ["replaced", "current"]
    assert len(dashboard.get("/api/recipes")) == 1


def test_an_evaluation_the_round_cant_afford(monkeypatch, script):
    keep_few(1, 1)
    usage = {"token_usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.6}}
    name, args = change()
    call = {"name": name, "args": args, "id": "1"}
    dear = AIMessage("", tool_calls=[call], response_metadata=usage)
    llm = script(dear, EVALUATE, recipe(), "Done.")
    agents = set_up(monkeypatch, llm)
    start()
    agents.seen.clear()
    waiting = answer()
    assert agents.seen == []
    why = "Its evaluations would go over the round's spending limit."
    assert llm.seen[-1][-1].text.startswith(f"Rolled back version 2: {why}")
    # The improver still gets to its recipe.
    assert waiting["stage"] == "recipe_waiting"
    assert (waiting["kept"], waiting["held_out_after"]) == (False, None)
    assert versions() == ["current", "rolled_back"]


def test_first_evaluations_the_round_cant_afford(monkeypatch, script):
    keep_few(2, 1)
    settings(round_spending_limit=0, agents=1)
    llm = script("Not reached.")
    agents = set_up(monkeypatch, llm)
    stopped = start()
    # With no limit to spend, the evaluation starts but none of its claims do.
    assert agents.seen == []
    assert llm.seen == []
    assert stopped["stage"] == "stopped"
    assert stopped["problem"] == (
        "The round reached its spending limit during its first evaluations."
    )
    assert latest() == stopped

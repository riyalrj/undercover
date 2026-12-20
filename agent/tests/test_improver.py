"""The improver's rounds, from the dashboard to the verdict, with scripted models."""

import pytest
from fastapi.testclient import TestClient
from langchain_core.exceptions import ModelAuthenticationError, ModelRateLimitError
from langchain_core.messages import AIMessage

from agent import api, improver, main, model, service
from agent.tests import dashboard
from agent.tests.improving import (
    BETTER,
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
from agent.tests.test_settings import Traces
from backend.database import ROOT
from backend.tests.playing import keep_few

pytestmark = pytest.mark.usefixtures("running_service")
FIRST_RECIPE = (ROOT / "backend" / "instructions" / "recipe.md").read_text("utf-8")


@pytest.fixture(autouse=True)
def small_sets():
    keep_few(1, 1)


def told(llm):
    """Return the last thing that the improver was told."""
    return llm.seen[-1][-1].text


def test_two_whole_rounds(monkeypatch, script, capsys, checkpointer):
    llm = script(READ, change(), EVALUATE, recipe(), "That's the round done.")
    agents = set_up(monkeypatch, llm)
    waiting = start()
    assert len(agents.seen) == 3
    assert waiting["stage"] == "change_waiting"
    assert waiting["proposal"]["text"] == BETTER
    assert versions() == ["current"]

    waiting = answer()
    assert len(agents.seen) == 6
    assert versions() == ["replaced", "current"]
    assert waiting["stage"] == "recipe_waiting"
    assert (waiting["kept"], waiting["why"]) == (
        True,
        "Accuracy improved by more than the noise.",
    )
    verdict = told(llm)
    assert verdict.startswith(
        "Kept version 2: Accuracy improved by more than the noise. "
        "Version 2 is now the current version.\n"
    )
    for name in ("held_out_before", "held_out_after", "evaluation_after"):
        assert f'"{name}"' in verdict
    assert len(dashboard.get("/api/recipes")) == 1

    finished = answer()
    assert told(llm) == "Saved as recipe version 2."
    assert (finished["stage"], finished["problem"]) == ("finished", None)
    assert len(dashboard.get("/api/recipes")) == 2
    assert finished["thread_id"] not in checkpointer.storage
    prompt = llm.seen[0][0].text
    assert prompt.endswith(FIRST_RECIPE)
    assert llm.seen[0][1].text == "Please carry out one round of your recipe."
    assert llm.settings["parallel_tool_calls"] is False
    lines = capsys.readouterr().out.splitlines()
    assert [line for line in lines if line.startswith("Round")] == [
        "Round 1: waiting for a handler",
        "Round 1: waiting for a handler",
        "Round 1: over.",
    ]

    second = script(READ, change(reasoning_effort="medium"), EVALUATE, "Done.")
    agents = set_up(monkeypatch, second)
    waiting = start()
    # Version 2 has its scores already, so nothing is evaluated again.
    assert agents.seen == []
    assert (waiting["based_on"], waiting["recipe_version"]) == (2, 2)
    assert second.seen[0][0].text.endswith(recipe()[1]["recipe"])
    finished = answer()
    assert finished["stage"] == "finished"
    assert finished["why"] == "Nothing improved by more than the noise."
    assert "Version 2 is now the current version." in second.seen[-1][-1].text
    assert versions() == ["replaced", "current", "rolled_back"]


def test_a_rejections_reason_reaches_the_improver(monkeypatch, script):
    llm = script(change(instructions="Decline everything."), change(), "Done.")
    set_up(monkeypatch, llm)
    start()
    waiting = answer("reject", "That would turn away good claims.")
    assert "That would turn away good claims." in told(llm)
    assert waiting["stage"] == "change_waiting"
    assert (waiting["proposal"]["number"], waiting["proposal"]["text"]) == (2, BETTER)
    assert versions() == ["current"]
    answer()
    assert told(llm) == "Saved as version 2. Run the evaluation next."


@pytest.mark.parametrize(
    ("proposal", "problem"),
    [
        (change(model="openai/gpt-5"), "openai/gpt-5 at low isn't allowed."),
        (change(reasoning_effort="high"), "openai/gpt-6-luna at high isn't allowed."),
        (change(instructions=" \n"), "Fill in all of these: instructions,"),
        (("propose_change", {"instructions": BETTER}), "Fill in all of these:"),
        (recipe(text=""), "Fill in all of these: recipe, reason."),
    ],
)
def test_a_proposal_that_goes_back_without_a_handler(
    monkeypatch, script, proposal, problem
):
    llm = script(proposal, "I'll leave it there.")
    set_up(monkeypatch, llm)
    finished = start()
    assert told(llm).startswith(problem)
    assert (finished["stage"], finished["reviews"]) == ("finished", [])
    assert versions() == ["current"]


def test_the_models_allowed_are_listed_for_it(monkeypatch, script):
    llm = script(change(model="openai/gpt-5"), "Done.")
    set_up(monkeypatch, llm)
    start()
    assert told(llm).endswith(
        "Choose from: openai/gpt-6-luna at none or low or medium; "
        "google/gemini-3.5-flash-lite at minimal or low; "
        "deepseek/deepseek-v4.1-flash at low."
    )


def test_one_change_and_one_recipe_for_each_round(monkeypatch, script):
    llm = script(change(), EVALUATE, change(), recipe(), recipe(), "Done.")
    set_up(monkeypatch, llm)
    start()
    answer()
    once = "A round makes one of these, and yours was approved. Carry on."
    assert told(llm) == once
    finished = answer()
    assert told(llm) == once
    assert finished["stage"] == "finished"
    assert [review["kind"] for review in finished["reviews"]] == ["change", "recipe"]


def test_an_evaluation_needs_a_change_first(monkeypatch, script):
    llm = script(EVALUATE, change(), EVALUATE, EVALUATE, "Done.")
    set_up(monkeypatch, llm)
    first = "There's no new version to evaluate. Propose a change first."
    start()
    assert told(llm) == first
    answer()
    assert told(llm) == first


def test_a_round_that_finds_nothing_to_propose(monkeypatch, script):
    set_up(monkeypatch, script(READ, "Nothing is worth changing."))
    finished = start()
    assert (finished["stage"], finished["version"]) == ("finished", None)
    assert versions() == ["current"]


def test_an_approval_waits_for_a_dispatch(monkeypatch, script, only, blocked):
    only("CLM-1001")
    set_up(monkeypatch, script(change(), EVALUATE, "Done."))
    before = start()
    choose = model.chat_model
    monkeypatch.setattr(model, "chat_model", lambda *_: blocked.llm)
    dashboard.post("/api/dispatches", {"agents": 1})
    blocked.started.wait(10)
    for decision in ("approve", "reject"):
        with pytest.raises(api.Refused, match="already working through a dispatch"):
            answer(decision, "Because.")
    assert latest() == before
    blocked.carry_on.set()
    wait()

    assert dashboard.get("/api/dispatches/latest")["status"] == "finished"
    monkeypatch.setattr(model, "chat_model", choose)
    finished = answer()
    assert (finished["stage"], finished["kept"]) == ("finished", True)


def test_other_runs_while_a_round_waits(monkeypatch, script, only):
    only("CLM-1001")
    set_up(monkeypatch, script(change(), "Done."))
    before = start()
    dashboard.post("/api/dispatches", {"agents": 1})
    wait()
    assert dashboard.get("/api/dispatches/latest")["status"] == "finished"
    evaluation = {"agents": 1, "claim_set": "evaluation", "tiny": False}
    dashboard.post("/api/evaluations", evaluation)
    wait()
    newest = dashboard.get("/api/evaluations")[0]
    assert (newest["status"], newest["round_id"]) == ("finished", None)
    assert latest() == before
    with pytest.raises(api.Refused, match="Round 1 is still open"):
        start()


def test_a_round_at_work_holds_everything_else_back(monkeypatch, script, blocked):
    """A claim of its evaluations is in hand here, for as long as the test likes."""
    agents = set_up(monkeypatch, script("Done."))
    agents.before = lambda _: next(blocked.llm.replies)
    dashboard.post("/api/rounds", {})
    blocked.started.wait(10)
    evaluation = {"agents": 1, "claim_set": "evaluation", "tiny": False}
    for path, body in (("dispatches", {"agents": 1}), ("evaluations", evaluation)):
        with pytest.raises(api.Refused, match="a round of the improver's work"):
            dashboard.post(f"/api/{path}", body)
    agents.before = lambda _: None
    blocked.carry_on.set()
    wait()
    assert latest()["stage"] == "finished"


def test_after_a_restart_a_waiting_round_carries_on(monkeypatch, script):
    before = script(READ, change())
    after = script(EVALUATE, "Done.")
    set_up(monkeypatch, before, after)
    start()
    with TestClient(service.app):
        assert latest()["stage"] == "change_waiting"
        finished = answer()
    assert (finished["stage"], finished["kept"]) == ("finished", True)
    # It remembers what it read before the restart.
    kinds = [message.type for message in after.seen[0]]
    assert kinds == ["system", "human", "ai", "tool", "ai", "tool"]


def test_a_round_at_work_when_the_service_stops_is_stopped():
    dashboard.post("/api/rounds/record", {"handler_id": "HND-01"})
    with TestClient(service.app):
        stopped = latest()
    assert stopped["stage"] == "stopped"
    assert "service stopped while the round was working" in stopped["problem"]


def test_thirty_model_calls_for_each_round(monkeypatch, script):
    """Counted across the pause, where 19 calls had been made."""
    llm = script(*[READ] * 18, change(), *[READ] * 50)
    set_up(monkeypatch, llm)
    start()
    assert len(llm.seen) == 19
    stopped = answer()
    assert len(llm.seen) == 30
    assert stopped["stage"] == "stopped"
    assert stopped["problem"].startswith("ModelCallLimitExceededError")
    assert versions() == ["current", "rolled_back"]


def test_a_busy_model_is_waited_for(monkeypatch, script):
    busy = [ModelRateLimitError("429"), ValueError("not JSON")]
    llm = script(*busy, *busy, "Done.")
    set_up(monkeypatch, llm)
    assert start()["stage"] == "finished"
    assert len(llm.seen) == 5


def test_any_other_failure_stops_the_round(monkeypatch, script):
    llm = script(change(), ModelAuthenticationError("No credit."), "Not reached.")
    set_up(monkeypatch, llm)
    start()
    stopped = answer()
    assert len(llm.seen) == 2
    assert stopped["stage"] == "stopped"
    assert stopped["problem"] == "ModelAuthenticationError: No credit."
    assert versions() == ["current", "rolled_back"]


def test_a_start_that_is_refused_lets_go(monkeypatch, script, running_service):
    """The service is asked by two handlers at once, so the backend's check is late."""
    set_up(monkeypatch, script(change()))
    start()
    late = running_service.post("/rounds", json={"handler_id": "HND-01"})
    assert late.status_code == 409
    assert late.json()["detail"].startswith("Round 1 is still open.")
    assert not service.running.lock.locked()


def test_each_rounds_cost_is_recorded(monkeypatch, script):
    usage = {"prompt_tokens": 9000, "completion_tokens": 400, "cost": 0.0011}
    priced = {"token_usage": usage}
    set_up(monkeypatch, script(AIMessage("Done.", response_metadata=priced)))
    grades = 3 * 0.00003
    assert start()["cost"] == pytest.approx(0.0011 + grades)


def test_a_round_is_one_session_and_its_claims_are_tagged(monkeypatch, script):
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "test-key")
    traces = Traces()
    monkeypatch.setattr(main, "CallbackHandler", lambda: traces)
    set_up(monkeypatch, script(change(), EVALUATE, recipe(), "Done."))
    start()
    answer()
    thread_id = answer()["thread_id"]
    sessions = traces.sessions
    assert sessions.pop(f"Round 1 {thread_id}") == []
    tags = sorted(sessions.values())
    assert tags == [[f"run-{run_id}", "round-1"] for run_id in range(1, 7)]
    assert all(session.startswith("CLM-") for session in sessions)


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (None, ("openai/gpt-6-luna", "medium", 300)),
        ("openrouter/free", ("openrouter/free", "default", 300)),
    ],
)
def test_the_improvers_own_model(monkeypatch, name, expected):
    if name:
        monkeypatch.setenv("MODEL_NAME", name)
    monkeypatch.setattr(model, "chat_model", lambda *choice: choice)
    assert improver.improver_model() == expected


def test_the_claims_save_nothing_in_the_improvers_thread(
    monkeypatch, script, checkpointer
):
    set_up(monkeypatch, script(change(), EVALUATE, recipe()))
    start()
    thread_id = answer()["thread_id"]
    assert list(checkpointer.storage) == [thread_id]
    assert list(checkpointer.storage[thread_id]) == [""]


def test_a_stop_while_a_round_waits(monkeypatch, script):
    set_up(monkeypatch, script(change()))
    start()
    stop()
    stopped = latest()
    assert (stopped["stage"], stopped["proposal"]) == ("stopped", None)
    assert stopped["stopped_by"] == "Dana Whitfield"
    assert versions() == ["current"]


def test_it_has_the_labs_four_tools():
    """The recipes name them."""
    tools = improver.improver_tools(improver.Client(1), 1)
    assert [tool.name for tool in tools] == [
        "read_results",
        "propose_change",
        "run_evaluation",
        "propose_recipe",
    ]

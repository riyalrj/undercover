"""What the improver's tests share: scripted proposals, and claims that get better."""

from collections.abc import Callable
from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from agent import meter, model, service
from agent.tests import dashboard
from backend.tests.playing import labels, wrongly

BETTER = "Decide as our handlers do.\n"
READ = ("read_results", {})
EVALUATE = ("run_evaluation", {})


def change(**changes):
    """Make a call to propose_change. Its instructions lead to the right decisions."""
    args = {
        "instructions": BETTER,
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
        "reason": "The agent missed what our handlers saw.",
    }
    return "propose_change", {**args, **changes}


def recipe(text="1. Read.\n2. Improve this recipe.\n"):
    """Make a call to propose_recipe."""
    return "propose_recipe", {"recipe": text, "reason": "Fewer steps."}


class ClaimAgents(BaseChatModel):
    """Decides each claim as the handler did, once its instructions say so."""

    answers: dict[str, tuple[str, float]]
    seen: list = []
    before: Callable[[str], Any] = lambda _: None

    @property
    def _llm_type(self):
        return "stub claim agents"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        claim_id = messages[1].text.removeprefix("Decide claim ").rstrip(".")
        self.seen.append(claim_id)
        self.before(claim_id)
        answer = self.answers[claim_id.split("-E")[0]]
        right = messages[0].text.startswith(BETTER)
        decision, payout = answer if right else wrongly(answer)
        args = {
            "reason": "The wording covers this.",
            "policy_section": "3. Trip Delay",
            "decision": decision,
            "payout": payout,
        }
        call = {"name": "record_decision", "args": args, "id": claim_id}
        reply = AIMessage(content="", tool_calls=[call])
        return ChatResult(generations=[ChatGeneration(message=reply)])


def set_up(monkeypatch: pytest.MonkeyPatch, *improvers: BaseChatModel) -> ClaimAgents:
    """Give each stretch of the improver's work the next of these models.

    The last one is kept for the stretches that follow.
    """
    both = {**labels("evaluation"), **labels("held_out")}
    answers = {key: (each["decision"], each["payout"]) for key, each in both.items()}
    agents = ClaimAgents(answers=answers, seen=[])
    following = list(improvers)

    def choose(*choice):
        # Only the improver asks for more time.
        if len(choice) < 3:
            return agents
        return following.pop(0) if len(following) > 1 else following[0]

    monkeypatch.setattr(model, "chat_model", choose)
    # Claims take no time here, so a slow moment on this computer can't decide a round.
    monkeypatch.setattr(meter, "monotonic", lambda: 0.0)
    return agents


def wait():
    """Wait for the agent to finish what it is doing."""
    with service.running.lock:
        pass


def start():
    """Start a round from the dashboard, and wait until it needs a handler."""
    dashboard.post("/api/rounds", {})
    wait()
    return latest()


def latest():
    """Return the newest round in full."""
    number = dashboard.get("/api/rounds")[0]["round_id"]
    return dashboard.get(f"/api/rounds/{number}")


def answer(decision="approve", reason=""):
    """Answer the proposal that is waiting, and wait until the next one."""
    waiting = latest()
    number = waiting["proposal"]["number"]
    body = {"number": number, "decision": decision, "reason": reason}
    dashboard.post(f"/api/rounds/{waiting['round_id']}/approval", body)
    wait()
    return latest()


def stop():
    """Stop the newest round, as a handler would."""
    number = dashboard.get("/api/rounds")[0]["round_id"]
    dashboard.post(f"/api/rounds/{number}/stop", {})


def versions():
    """Return what became of each version, from the first to the last."""
    return [each["status"] for each in reversed(dashboard.get("/api/configurations"))]

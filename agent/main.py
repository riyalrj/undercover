"""The harness: it works one claim from where it stands, whatever goes wrong."""

import os
from collections import defaultdict
from collections.abc import Sequence
from textwrap import shorten
from threading import Lock
from typing import Any, NamedTuple
from uuid import uuid4

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langfuse.langchain import CallbackHandler
from langgraph.types import Command

from agent import api, model
from agent.graph import MAX_MODEL_CALLS, claim_graph, progress
from agent.meter import Meter

# Held by whoever is working a claim in this process, so that a dispatch and a sign-off
# never work the same one at once.
locks: defaultdict[str, Lock] = defaultdict(Lock)


class Setup(NamedTuple):
    """What claims that are worked together share."""

    configuration: dict[str, Any]
    run_id: int | None = None
    round_id: int | None = None

    def tags(self) -> list[str]:
        """Return the tags that find the claims of a run, or of a round, together."""
        numbers = {"run": self.run_id, "round": self.round_id}
        return [f"{kind}-{number}" for kind, number in numbers.items() if number]


class Report(NamedTuple):
    """How the work on a claim ended."""

    line: str
    back_in_the_queue: bool = False


def tracing(name: str, session: str, tags: Sequence[str] = ()) -> RunnableConfig:
    """Trace some work under a name in a Langfuse session, if its keys are set."""
    if not os.getenv("LANGFUSE_SECRET_KEY"):
        return {}
    return {
        "run_name": name,
        "callbacks": [CallbackHandler()],
        "metadata": {"langfuse_session_id": session, "langfuse_tags": list(tags)},
    }


def run(claim: dict[str, Any], setup: Setup, meter: Meter) -> None:
    """Take a claim as far as it can go: decided, waiting for a sign-off or paid."""
    claim_id, thread_id = claim["claim_id"], claim["thread_id"]
    config: RunnableConfig = {
        **tracing(claim_id, f"{claim_id} {thread_id}", setup.tags()),
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 3 * MAX_MODEL_CALLS,
        # One tool at a time, so the first of two decisions is the one that counts.
        "max_concurrency": 1,
    }
    version = setup.configuration
    llm = model.chat_model(version["model"], version["reasoning_effort"])
    graph = claim_graph(claim_id, version["instructions"], llm, progress(), meter)
    if claim["sign_off"]:
        signed_off_by = claim["sign_off"]["handler_name"]
        step = Command(resume={"handler": signed_off_by})
    elif graph.get_state(config).values:
        step = None  # LangGraph carries on from the last saved step.
    else:
        step = {"messages": [HumanMessage(f"Decide claim {claim_id}.")]}
    graph.invoke(step, config, durability="sync")


def outcome(claim: dict[str, Any]) -> str:
    """Describe the decision on a claim."""
    decision = claim["outcome"]["decision"]
    if decision != "approve":
        return {"decline": "declined", "refer": "referred"}[decision]
    approved = f"approved ${claim['outcome']['payout']:,.2f}"
    if claim["payment"]:
        return f"{approved}, paid"
    waiting = claim["status"] == "awaiting_sign_off"
    return f"{approved}, {'waiting for sign-off' if waiting else 'not paid yet'}"


def settle(claim_id: str, problem: str) -> Report:
    """Put a claim back if it wasn't decided, and say how the work on it ended."""
    url = f"/api/claims/{claim_id}"
    claim = api.get(url)
    if claim["outcome"]:
        unpaid = claim["status"] == "in_progress"
        ending = outcome(claim) + (f". {problem}" if unpaid else "")
        return Report(f"{claim_id}: {ending}")
    claim = api.post(f"{url}/failure", {"reason": problem})
    again = claim["status"] == "waiting"
    ending = "back in the queue" if again else "left for a handler"
    return Report(f"{claim_id}: failed, {ending}. {problem}", again)


def describe(error: BaseException) -> str:
    """Name an error and give the start of its message."""
    return f"{type(error).__name__}: {shorten(str(error), 200)}"


def clear(thread_id: str) -> None:
    """Delete the saved progress of an evaluation's copy."""
    progress().delete_thread(thread_id)


def carry_on(claim: dict[str, Any], setup: Setup) -> Report:
    """Work a claim in progress, and settle it unless the model is too busy."""
    claim_id = claim["claim_id"]
    problem = "It finished without a decision."
    meter = Meter(claim_id, setup.run_id)
    try:
        run(claim, setup, meter)
    except model.BUSY:
        raise
    except Exception as error:
        problem = describe(error)
    finally:
        meter.record()
    report = settle(claim_id, problem)
    if claim["copy_of"]:
        # An evaluation is done with a copy here, even one held for a sign-off.
        clear(claim["thread_id"])
    return report


def current_setup() -> Setup:
    """Return what a claim that isn't in a run is worked with."""
    return Setup(api.get("/api/configuration"))


def start(claim_id: str) -> dict[str, Any]:
    """Start a claim, unless it is already in progress, and return it.

    The backend refuses one whose round is over, and one in progress finds that out by
    adding no steps.
    """
    url = f"/api/claims/{claim_id}"
    claim = api.get(url)
    if claim["status"] == "in_progress":
        api.post(f"{url}/steps", {"steps": []})
        return claim
    return api.post(f"{url}/start", {"thread_id": str(uuid4())})


def work(claim_id: str, setup: Setup) -> Report:
    """Work a claim from where it stands, and say how it ended.

    This is the one way to the claim agent. A rate limit or a timeout is let through,
    with the claim still in progress, so that working it again carries on.
    """
    if not locks[claim_id].acquire(blocking=False):
        return Report(f"{claim_id}: skipped, as it is being paid after a sign-off")
    try:
        return carry_on(start(claim_id), setup)
    except api.Refused as refusal:
        return Report(f"{claim_id}: {refusal}")
    finally:
        locks[claim_id].release()


def resume(claim_id: str) -> str | None:
    """Carry on with a claim that a handler has signed off, and with no other."""
    with locks[claim_id]:
        claim = api.get(f"/api/claims/{claim_id}")
        if claim["status"] == "in_progress" and claim["sign_off"]:
            return carry_on(claim, current_setup()).line
    return None

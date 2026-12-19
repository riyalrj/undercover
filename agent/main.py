"""The UnderCover Agent, at work on one claim."""

import os
from textwrap import shorten
from typing import Any
from uuid import uuid4

from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langfuse.langchain import CallbackHandler
from langgraph.types import Command

from agent import api, model
from agent.graph import MAX_MODEL_CALLS, claim_graph, progress
from agent.meter import Meter


def tracing(claim_id: str, thread_id: str) -> RunnableConfig:
    """Trace a claim's work in one Langfuse session, if Langfuse's keys are set."""
    if not os.getenv("LANGFUSE_SECRET_KEY"):
        return {}
    return {
        "run_name": claim_id,
        "callbacks": [CallbackHandler()],
        "metadata": {"langfuse_session_id": f"{claim_id} {thread_id}"},
    }


def run(claim: dict[str, Any], meter: Meter) -> None:
    """Take a claim as far as it can go: decided, waiting for a sign-off or paid."""
    claim_id, thread_id = claim["claim_id"], claim["thread_id"]
    config: RunnableConfig = {
        **tracing(claim_id, thread_id),
        "configurable": {"thread_id": thread_id},
        "recursion_limit": 3 * MAX_MODEL_CALLS,
        # One tool at a time, so the first of two decisions is the one that counts.
        "max_concurrency": 1,
    }
    with progress() as checkpointer:
        graph = claim_graph(claim_id, model.chat_model(), checkpointer, meter)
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


def settle(claim_id: str, problem: str) -> str:
    """Put a claim back if it wasn't decided, and say how the work on it ended."""
    url = f"/api/claims/{claim_id}"
    claim = api.get(url)
    if claim["outcome"]:
        unpaid = claim["status"] == "in_progress"
        return f"{claim_id}: {outcome(claim)}" + (f". {problem}" if unpaid else "")
    claim = api.post(f"{url}/failure", {"reason": problem})
    again = claim["status"] == "waiting"
    ending = "back in the queue" if again else "left for a handler"
    return f"{claim_id}: failed, {ending}. {problem}"


def describe(error: Exception) -> str:
    """Name an error and give the start of its message."""
    return f"{type(error).__name__}: {shorten(str(error), 200)}"


def carry_on(claim: dict[str, Any]) -> str:
    """Work a claim in progress, whatever goes wrong, and say how it ended."""
    problem = "It finished without a decision."
    meter = Meter(claim["claim_id"], None)
    try:
        run(claim, meter)
    except Exception as error:
        problem = describe(error)
    report = settle(claim["claim_id"], problem)
    meter.record()
    return report


def work(claim_id: str) -> str:
    """Work a claim from where it stands, and say how it ended."""
    url = f"/api/claims/{claim_id}"
    claim = api.get(url)
    if claim["status"] != "in_progress":
        claim = api.post(f"{url}/start", {"thread_id": str(uuid4())})
    return carry_on(claim)


def resume(claim_id: str) -> str | None:
    """Carry on with a claim that a handler has signed off, and with no other."""
    claim = api.get(f"/api/claims/{claim_id}")
    signed_off = claim["status"] == "in_progress" and claim["sign_off"]
    return carry_on(claim) if signed_off else None

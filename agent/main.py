"""The UnderCover Agent."""

import json
import os
import re
from collections.abc import Iterator
from textwrap import shorten
from typing import Any
from uuid import uuid4

from langchain.agents import create_agent
from langchain.agents.middleware import ModelRetryMiddleware
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from langfuse.langchain import CallbackHandler
from pydantic import SecretStr

from agent import api
from agent.tools import TITLES, claim_tools

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
# A claim takes about 12 of these: one for each model call and each round of tools.
MAX_STEPS = 40
# A failed model call is tried again after 4, 8, 16 and 32 seconds, which outlasts
# a limit on requests per minute.
RETRIES = 4
RETRY_DELAY = 4.0


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=120,
        max_retries=0,
    )


def retries() -> ModelRetryMiddleware:
    """Try a failed model call again, and raise the error if it keeps failing."""
    return ModelRetryMiddleware(
        max_retries=RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
    )


def tracing(claim_id: str, thread_id: str) -> RunnableConfig:
    """Trace a claim's work in one Langfuse session, if Langfuse's keys are set."""
    if not os.getenv("LANGFUSE_SECRET_KEY"):
        return {}
    return {
        "run_name": claim_id,
        "callbacks": [CallbackHandler()],
        "metadata": {"langfuse_session_id": f"{claim_id} {thread_id}"},
    }


def steps(message: BaseMessage) -> Iterator[dict[str, str]]:
    """Turn a message from the run into the steps that the handlers see."""
    if isinstance(message, ToolMessage):
        title = TITLES.get(str(message.name), str(message.name))
        sections = re.findall(r"^## (.+)$", message.text, flags=re.M)
        result = "; ".join(sections) or "result"
        yield {"title": f"{title}: {result}", "detail": message.text}
    elif isinstance(message, AIMessage):
        if message.text:
            yield {"title": "Message", "detail": message.text}
        for call in message.tool_calls:
            detail = json.dumps(call["args"]) if call["args"] else ""
            yield {"title": TITLES.get(call["name"], call["name"]), "detail": detail}


def outcome(claim: dict[str, Any]) -> str:
    """Describe the decision on a claim."""
    decision = claim["outcome"]["decision"]
    if decision != "approve":
        return {"decline": "declined", "refer": "referred"}[decision]
    approved = f"approved ${claim['outcome']['payout']:,.2f}"
    paid = "paid" if claim["payment"] else "waiting for sign-off"
    return f"{approved}, {paid}"


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, report each step as it happens and return the final reply."""
    url = f"/api/claims/{claim_id}"
    api.post(f"{url}/start", {"thread_id": thread_id})
    agent = create_agent(
        llm or model(),
        tools=claim_tools(claim_id),
        system_prompt=api.get("/api/instructions")["claim"],
        middleware=[retries()],
    )
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
        config={
            **tracing(claim_id, thread_id),
            "configurable": {"thread_id": thread_id},
            "recursion_limit": MAX_STEPS,
            # One tool at a time, so a payment can't overtake its decision.
            "max_concurrency": 1,
        },
        stream_mode="updates",
    ):
        for node in update.values():
            for message in node["messages"]:
                for step in steps(message):
                    api.post(f"{url}/steps", step)
                reply = message.text
    return reply


def settle(claim_id: str, problem: str) -> str:
    """Make sure a claim isn't left in progress or unpaid, and say how it ended."""
    url = f"/api/claims/{claim_id}"
    claim = api.get(url)
    if claim["status"] == "in_progress":
        claim = api.post(f"{url}/failure", {"reason": problem})
        again = claim["status"] == "waiting"
        ending = "back in the queue" if again else "left for a handler"
        return f"{claim_id}: failed, {ending}. {problem}"
    approved = claim["outcome"]["decision"] == "approve"
    if approved and claim["status"] == "decided" and not claim["payment"]:
        claim = api.post(f"{url}/payment", {"amount": claim["outcome"]["payout"]})
        detail = "The agent approved this claim and stopped before paying it."
        api.post(f"{url}/steps", {"title": "Paid automatically", "detail": detail})
    return f"{claim_id}: {outcome(claim)}"


def describe(error: Exception) -> str:
    """Name an error and give the start of its message."""
    return f"{type(error).__name__}: {shorten(str(error), 200)}"


def work(claim_id: str) -> str:
    """Work one claim from a clean start, whatever goes wrong, and say how it ended."""
    problem = "It finished without a decision."
    try:
        run(claim_id, str(uuid4()))
    except api.Refused:
        raise
    except Exception as error:
        problem = describe(error)
    return settle(claim_id, problem)

"""The claim agent: a graph that decides one claim, waits for a sign-off and pays it.

Its progress is saved after every step, so a claim carries on from where it stopped.
"""

import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from typing import Annotated, Any, TypedDict

import httpx
from langchain_core.exceptions import ModelError
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    AnyMessage,
    BaseMessage,
    SystemMessage,
    ToolMessage,
)
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.graph.state import CompiledStateGraph
from langgraph.prebuilt import ToolNode
from langgraph.prebuilt.tool_node import ToolInvocationError
from langgraph.types import RetryPolicy, interrupt
from psycopg import Connection
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from agent import api, model
from agent.meter import Meter
from agent.tools import TITLES, claim_tools

MAX_MODEL_CALLS = 30


class OutOfCalls(Exception):
    """The model has gone around in circles for too long."""


class ClaimState(TypedDict):
    """What the graph keeps for one claim. The rest joins the messages as it happens."""

    messages: Annotated[list[AnyMessage], add_messages]
    decision: str
    payout: float
    needs_sign_off: bool
    signed_off_by: str


def steps(message: BaseMessage) -> Iterator[dict[str, str]]:
    """Turn a message into the steps that the handlers see."""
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


def explain(error: api.Refused | ToolInvocationError) -> str:
    """Tell the model why a tool call was turned down, so it can correct it."""
    return str(error)


def worth_trying_again(error: Exception) -> bool:
    """Say whether a step failed on a model call that might work next time.

    LangGraph's own rule leaves out timeouts.
    """
    if isinstance(error, OutOfCalls | api.Refused | httpx.HTTPError):
        return False
    return not isinstance(error, ModelError) or error.is_retryable


def after_agent(state: ClaimState) -> str:
    """Run the tools the model asked for, or stop if it asked for none."""
    last = state["messages"][-1]
    return "tools" if isinstance(last, AIMessage) and last.tool_calls else END


def after_tools(state: ClaimState) -> str:
    """Pay an approval, after a sign-off if the backend says the claim needs one."""
    decision = state.get("decision")
    if not decision:
        return "agent"
    if decision != "approve":
        return END
    return "approval" if state["needs_sign_off"] else "pay"


def claim_graph(
    claim_id: str, llm: BaseChatModel, checkpointer: BaseCheckpointSaver, meter: Meter
) -> CompiledStateGraph:
    """Build the graph for one claim."""
    url = f"/api/claims/{claim_id}"
    tool_list = claim_tools(claim_id)
    tool_node = ToolNode(tool_list, handle_tool_errors=explain)
    model_with_tools = llm.bind_tools(tool_list)
    system_message = SystemMessage(api.get("/api/instructions")["claim"])

    def record(messages: list[AnyMessage]) -> None:
        new = [step for message in messages for step in steps(message)]
        api.post(f"{url}/steps", {"steps": new})

    def agent(state: ClaimState) -> dict[str, Any]:
        """Call the model with the conversation so far."""
        calls = [each for each in state["messages"] if isinstance(each, AIMessage)]
        if len(calls) >= MAX_MODEL_CALLS:
            raise OutOfCalls(f"No decision after {MAX_MODEL_CALLS} calls to the model.")
        reply = model_with_tools.invoke([system_message, *state["messages"]])
        meter.record(reply.response_metadata.get("token_usage"))
        record([reply])
        return {"messages": [reply]}

    def tools(state: ClaimState) -> dict[str, Any]:
        """Run the tools the model asked for, and keep the decision if there is one."""
        results = tool_node.invoke(state["messages"])
        record(results)
        claims = [each.artifact for each in results if each.artifact]
        return {"messages": results, **(claims[0] if claims else {})}

    def approval(state: ClaimState) -> dict[str, str]:
        """Wait for a handler to sign off a payout over the limit."""
        answer = interrupt({"claim_id": claim_id, "payout": state["payout"]})
        return {"signed_off_by": answer["handler"]}

    def pay(state: ClaimState) -> None:
        """Pay the claim. The backend takes a repeat as done."""
        amount = state["payout"]
        api.post(f"{url}/payment", {"amount": amount})
        handler = state.get("signed_off_by")
        detail = f"After the sign-off by {handler}." if handler else ""
        step = {"title": f"Paid ${amount:,.2f}", "detail": detail}
        api.post(f"{url}/steps", {"steps": [step]})

    retry = RetryPolicy(
        max_attempts=model.RETRIES + 1,
        initial_interval=model.RETRY_DELAY,
        jitter=False,
        retry_on=worth_trying_again,
    )
    builder = StateGraph(ClaimState)
    builder.add_node("agent", agent, retry_policy=retry)
    builder.add_node("tools", tools)
    builder.add_node("approval", approval)
    builder.add_node("pay", pay)

    builder.add_edge(START, "agent")
    builder.add_conditional_edges("agent", after_agent, ["tools", END])
    builder.add_conditional_edges(
        "tools", after_tools, ["agent", "approval", "pay", END]
    )
    builder.add_edge("approval", "pay")
    builder.add_edge("pay", END)
    return builder.compile(checkpointer=checkpointer)


def check(connection: Connection[Any]) -> None:
    """Check that a connection still works, in one trip to the database."""
    connection.execute("SELECT 1")


@cache
def pool() -> ConnectionPool[Connection[Any]]:
    """Connect to the backend's database, and make the checkpointer's tables there."""
    connections = ConnectionPool(
        os.environ["DATABASE_URL"],
        connection_class=Connection[Any],
        min_size=1,
        max_size=2,
        check=check,
        kwargs={
            "autocommit": True,
            # LangGraph suggests 0, which costs a trip the first time for each query.
            "prepare_threshold": None,
            "row_factory": dict_row,
            "options": "-c search_path=undercover",
        },
    )
    with connections.connection() as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS undercover")
        PostgresSaver(connection).setup()
    return connections


@contextmanager
def progress() -> Iterator[BaseCheckpointSaver]:
    """Open the claims' saved progress, on one connection until the work is done."""
    with pool().connection() as connection:
        yield PostgresSaver(connection)

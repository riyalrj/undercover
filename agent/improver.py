"""The improver: an agent that follows a recipe to make the claim agent better.

It only proposes. Each proposal waits for a handler, and the backend saves what they
approve, scores it and keeps it or rolls it back.
"""

import json
import os
from collections.abc import Callable, Sequence
from contextvars import Context
from typing import Any

import httpx
from langchain.agents import create_agent
from langchain.agents.middleware import (
    AgentMiddleware,
    HumanInTheLoopMiddleware,
    ModelCallLimitMiddleware,
    ModelRequest,
    ModelResponse,
    ModelRetryMiddleware,
)
from langchain_core.exceptions import ModelError
from langchain_core.messages import AnyMessage, HumanMessage, ToolCall, ToolMessage
from langchain_core.tools import BaseTool, tool
from langchain_openai import ChatOpenAI
from langgraph.prebuilt.tool_node import ToolCallRequest
from langgraph.types import Command

from agent import api, dispatcher, main, model
from agent.graph import MAX_MODEL_CALLS, progress
from agent.rounds import Client

# Writing a good change takes more thought than deciding a claim, and more time.
TIMEOUT = 300
INSTRUCTIONS = """You improve UnderCover's claim agent, an AI agent that decides \
travel insurance claims.

# What you are here for

The claim agent should decide claims as our handlers do, for the reasons they give, at \
a cost and speed the business can accept. It is judged on held-out claims that you \
never see, so a change is only worth making if it would also help with claims like the \
ones you read about.

# What you can change

A version of the claim agent is its instructions, its model and its reasoning effort. \
When it works a claim, it has:

- its instructions, followed by the contents of the policy wording and the claims \
manual, which are added for it
- the claim, the customer's policy and their earlier claims
- tools to read any section of the two documents, to work out a payout and to record \
its decision

The policy wording and the claims manual are the rules it applies, and they stay as \
they are.

# What makes a good proposal

- The instructions are complete and ready to use, without the contents.
- It never names a claim or a customer, or leans on a detail that only one claim has.
- The model and the reasoning effort are among those allowed.
- The reason tells a claims handler, in plain words, what you saw, what you changed \
and why it should help. They approve or reject the proposal from it.

A handler who rejects a proposal says why, and a better one can follow. A round makes \
one change to the claim agent and one to your recipe. If nothing is worth changing, \
say so and finish.

# Your recipe

Follow your recipe one step at a time, for this round only.

"""
BEGIN = HumanMessage("Please carry out one round of your recipe.")
# What a handler decides on, and which arguments each needs.
PROPOSALS = {
    "propose_change": ("instructions", "model", "reasoning_effort", "reason"),
    "propose_recipe": ("recipe", "reason"),
}


class Stopped(Exception):
    """A handler has stopped the round."""


def evaluate(client: Client, agents: int) -> None:
    """Work every evaluation that the round still needs."""
    while run_id := client.next_evaluation():
        # In a context of its own, a claim's graph and its trace are apart from ours.
        Context().run(dispatcher.work_run, run_id, agents, client.round_id)


def improver_tools(client: Client, agents: int) -> list[BaseTool]:
    """Make the improver's tools for one round."""

    @tool
    def read_results() -> str:
        """Read the current version of the claim agent's configuration, its scores, its mistakes and weakest explanations on the evaluation set, the earlier rounds, the objectives, what is left to spend and the models allowed."""  # noqa: E501
        return json.dumps(client.results(), indent=1, ensure_ascii=False)

    @tool(parse_docstring=True)
    def propose_change(
        instructions: str, model: str, reasoning_effort: str, reason: str
    ) -> str:
        """Propose a new version of the claim agent's configuration. A handler reviews it before it's saved.

        Args:
            instructions: The claim agent's complete instructions, without the contents
            model: One of the models allowed
            reasoning_effort: A reasoning effort allowed for that model
            reason: What you saw, what you changed and why it should help
        """  # noqa: E501
        # Recording the handler's approval has saved it.
        return f"Saved as version {client.get()['version']}. Run the evaluation next."

    @tool
    def run_evaluation() -> str:
        """Run the new version once on the evaluation set and twice on the held-out set, then have our rule keep it or roll it back."""  # noqa: E501
        evaluate(client, agents)
        verdict = client.verdict()
        ending = "Kept" if verdict["kept"] else "Rolled back"
        scores = {name: verdict[name] for name in verdict if name.startswith("held")}
        scores["evaluation_after"] = verdict["evaluation_after"]
        return (
            f"{ending} version {verdict['version']}: {verdict['why']} "
            f"Version {verdict['current_version']} is now the current version.\n"
            f"{json.dumps(scores, indent=1)}"
        )

    @tool(parse_docstring=True)
    def propose_recipe(recipe: str, reason: str) -> str:
        """Propose a new version of your recipe for improving the claim agent. A handler reviews it before it's saved.

        Args:
            recipe: The complete new recipe
            reason: What this round showed, and why the new recipe should lead to better changes
        """  # noqa: E501
        return f"Saved as recipe version {client.recipe_version()}."

    return [read_results, propose_change, run_evaluation, propose_recipe]


def find_problem(
    call: ToolCall, messages: Sequence[AnyMessage], models: list[dict[str, Any]]
) -> str | None:
    """Say what is wrong with a proposal, before a handler is asked about it.

    This runs again when the handler has answered, so it looks only at what can't have
    changed in the meantime: the conversation and the round's own settings.
    """
    name, args = call["name"], call["args"]
    if name not in PROPOSALS:
        return None
    answers = [each for each in messages if isinstance(each, ToolMessage)]
    if any(each.name == name and each.text.startswith("Saved") for each in answers):
        return "A round makes one of these, and yours was approved. Carry on."
    if not all(str(args.get(needed) or "").strip() for needed in PROPOSALS[name]):
        return f"Fill in all of these: {', '.join(PROPOSALS[name])}."
    allowed = {each["model"]: each["reasoning_efforts"] for each in models}
    if name == "propose_change" and args["reasoning_effort"] not in allowed.get(
        args["model"], []
    ):
        choices = "; ".join(
            f"{each} at {' or '.join(allowed[each])}" for each in allowed
        )
        return (
            f"{args['model']} at {args['reasoning_effort']} isn't allowed. "
            f"Choose from: {choices}."
        )
    return None


class Harness(AgentMiddleware):
    """Wraps the improver's calls: one at a time, recorded, and none after a stop."""

    def __init__(self, client: Client, models: list[dict[str, Any]]) -> None:
        """Take the round and the models it allows."""
        super().__init__()
        self.client = client
        self.models = models

    def can_be_asked(self, request: ToolCallRequest) -> bool:
        """Say whether a proposal is fit to wait for a handler."""
        messages = request.state["messages"]
        return find_problem(request.tool_call, messages, self.models) is None

    def wrap_model_call(
        self,
        request: ModelRequest[Any],
        handler: Callable[[ModelRequest[Any]], ModelResponse[Any]],
    ) -> ModelResponse[Any]:
        """Call the model if the round is still open, and record what it used."""
        if self.client.get()["stage"] == "stopped":
            raise Stopped("No more of its model calls start.")
        settings = {**request.model_settings, "parallel_tool_calls": False}
        response = handler(request.override(model_settings=settings))
        for message in response.result:
            self.client.record_work(message.response_metadata.get("token_usage") or {})
        return response

    def wrap_tool_call(
        self,
        request: ToolCallRequest,
        handler: Callable[[ToolCallRequest], ToolMessage | Command[Any]],
    ) -> ToolMessage | Command[Any]:
        """Run a tool, or tell the improver why it was turned down."""
        call = request.tool_call
        problem = find_problem(call, request.state["messages"], self.models)
        if problem is None:
            try:
                return handler(request)
            except api.Refused as refusal:
                problem = str(refusal)
        return ToolMessage(problem, name=call["name"], tool_call_id=str(call["id"]))


def worth_trying_again(error: Exception) -> bool:
    """Say whether a model call might work next time."""
    if isinstance(error, (Stopped, api.Refused, httpx.HTTPError)):
        return False
    return not isinstance(error, ModelError) or error.is_retryable


def improver_model() -> ChatOpenAI:
    """Return the improver's own model, or the one in MODEL_NAME."""
    if name := os.getenv("MODEL_NAME"):
        return model.chat_model(name, "default", TIMEOUT)
    return model.chat_model("openai/gpt-6-luna", "medium", TIMEOUT)


def make_improver(client: Client, details: dict[str, Any]) -> Any:
    """Build the improver for a round, with the round's recipe and settings."""
    settings = details["settings"]
    harness = Harness(client, settings["models"])
    retry = ModelRetryMiddleware(
        max_retries=dispatcher.ATTEMPTS - 1,
        retry_on=worth_trying_again,
        on_failure="error",
        initial_delay=model.RETRY_DELAY,
        max_delay=64,
        jitter=False,
    )
    limit = ModelCallLimitMiddleware(
        thread_limit=MAX_MODEL_CALLS, exit_behavior="error"
    )
    approval = HumanInTheLoopMiddleware(
        interrupt_on={
            name: {
                "allowed_decisions": ["approve", "reject"],
                "when": harness.can_be_asked,
            }
            for name in PROPOSALS
        }
    )
    middleware: list[AgentMiddleware[Any, Any, Any]] = [retry, harness, limit, approval]
    return create_agent(
        model=improver_model(),
        tools=improver_tools(client, settings["agents"]),
        system_prompt=INSTRUCTIONS + details["recipe"],
        middleware=middleware,
        checkpointer=progress(),
    )


def to_proposal(call: dict[str, Any]) -> dict[str, Any]:
    """Turn the tool call that waits for a handler into what the backend records."""
    args = call["args"]
    change = call["name"] == "propose_change"
    return {
        "kind": "change" if change else "recipe",
        "text": args["instructions" if change else "recipe"],
        "model": args.get("model"),
        "reasoning_effort": args.get("reasoning_effort"),
        "reason": args["reason"],
    }


def improve(client: Client, details: dict[str, Any], step: Any) -> bool:
    """Run the improver until it waits for a handler, or has finished."""
    number, thread_id = client.round_id, details["thread_id"]
    config = {
        **main.tracing(f"Improver round {number}", f"Round {number} {thread_id}"),
        "configurable": {"thread_id": thread_id},
    }
    improver = make_improver(client, details)
    result = improver.invoke(step, config, durability="sync")
    if "__interrupt__" not in result:
        return False
    [call] = result["__interrupt__"][0].value["action_requests"]
    client.propose(to_proposal(call))
    return True


def work(client: Client, step: Any) -> None:
    """Take a round on until it waits for a handler or is over, whatever goes wrong."""
    details = client.get()
    name, problem = f"Round {client.round_id}", None
    try:
        if details["stage"] == "first_evaluations":
            evaluate(client, details["settings"]["agents"])
        if improve(client, details, step):
            print(f"{name}: waiting for a handler", flush=True)
            return
    except Exception as error:
        problem = main.describe(error)
    client.finish(problem)
    progress().delete_thread(details["thread_id"])
    print(f"{name}: over.{f' {problem}' if problem else ''}", flush=True)


def begin(client: Client) -> None:
    """Work a new round: its first evaluations, if it needs them, then the improver."""
    work(client, {"messages": [BEGIN]})


def carry_on(client: Client, decision: str, reason: str) -> None:
    """Give the improver a handler's answer, and let it carry on."""
    answer = {"type": decision}
    if decision == "reject":
        answer["message"] = reason
    work(client, Command(resume={"decisions": [answer]}))

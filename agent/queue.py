"""The queue agent, which plans a run and hands each claim to a claim agent."""

import json
from contextvars import Context
from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict

from langchain.agents import AgentState, create_agent
from langchain.agents.middleware import AgentMiddleware, after_model
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.tools import BaseTool, tool
from langgraph.runtime import Runtime

from agent import api, main, model

# What the queue agent sees of a claim. It doesn't need the customer's name.
COLUMNS = (
    "claim_id",
    "claim_type",
    "summary",
    "submitted_on",
    "amount_claimed",
    "failures",
)
# The most steps a run can take: one for each model call and each round of tools.
STEPS_TO_PLAN = 20
STEPS_PER_CLAIM = 12


class Todo(TypedDict):
    """An item on the to-do list."""

    content: str
    status: Literal["to_do", "in_progress", "done", "left_for_handler"]


@dataclass
class Run:
    """One run over the queue: its cap, and the claims it has handed over so far."""

    run_id: int
    max_claims: int
    taken: set[str] = field(default_factory=set)


def waiting() -> list[dict[str, Any]]:
    """Return the waiting claims, in queue order."""
    return [claim for claim in api.get("/api/claims") if claim["status"] == "waiting"]


def finish_earlier_work() -> None:
    """Carry on with every claim left in progress, and close a run that was stopped."""
    reports: list[str] = []
    for claim in api.get("/api/claims"):
        if claim["status"] == "in_progress":
            reports.append(main.work(claim["claim_id"]))
            print(reports[-1], flush=True)
    run = api.get("/api/runs/latest")
    if run and not run["finished_at"]:
        summary = "This run was stopped before it finished."
        if reports:
            summary += f" The next run carried on with its work. {'. '.join(reports)}."
        api.post(f"/api/runs/{run['run_id']}/finish", {"summary": summary})


def unfinished(run: Run) -> str:
    """Say which claims the run has missed and which to-do items are still open."""
    claims = waiting()
    again = [claim for claim in claims if claim["claim_id"] in run.taken]
    new = [claim for claim in claims if claim["claim_id"] not in run.taken]
    missed = [
        claim["claim_id"] + (" (failed once)" if claim["failures"] else "")
        for claim in again + new[: run.max_claims - len(run.taken)]
    ]
    todos = api.get("/api/runs/latest")["todos"]
    items = [t["content"] for t in todos if t["status"] in {"to_do", "in_progress"}]
    reminders = []
    if missed:
        reminders.append(f"These claims are still waiting: {', '.join(missed)}.")
    if items:
        reminders.append(f"Your to-do list still has open items: {'; '.join(items)}.")
    return " ".join(reminders)


def finishing_check(run: Run) -> AgentMiddleware:
    """Send the agent back to work if it stops with something left to do."""
    sent: set[str] = set()

    @after_model(can_jump_to=["model"])
    def check(state: AgentState, _: Runtime) -> dict[str, Any] | None:
        last = state["messages"][-1]
        if isinstance(last, AIMessage) and last.tool_calls:
            return None
        reminder = unfinished(run)
        # The same reminder twice means the agent is ignoring it, so let it finish.
        if not reminder or reminder in sent:
            return None
        sent.add(reminder)
        ask = f"{reminder} Deal with this, then write your summary again."
        return {"messages": [HumanMessage(ask)], "jump_to": "model"}

    return check


def queue_tools(run: Run) -> list[BaseTool]:
    """Return the tools for one run over the queue."""

    @tool
    def read_queue() -> str:
        """List the waiting claims, and say how many claims this run can work."""
        claims = [{column: claim[column] for column in COLUMNS} for claim in waiting()]
        return json.dumps({"this_run_can_work": run.max_claims, "waiting": claims})

    @tool(parse_docstring=True)
    def write_todos(todos: list[Todo]) -> str:
        """Save the to-do list that the claims team watches, in place of the last one.

        Args:
            todos: Every item on the list, in order, with where it stands now.
        """
        try:
            api.request("PUT", f"/api/runs/{run.run_id}/todos", {"todos": todos})
        except api.Refused as refusal:
            return str(refusal)
        return "Saved."

    @tool(parse_docstring=True)
    def work_claim(claim_id: str) -> str:
        """Hand a waiting claim to a claim agent, which works it and reports back.

        Args:
            claim_id: The claim's id, such as CLM-1001.
        """
        if claim_id not in {claim["claim_id"] for claim in waiting()}:
            return f"{claim_id} isn't waiting."
        if claim_id not in run.taken and len(run.taken) >= run.max_claims:
            return f"This run works up to {run.max_claims} claims. Leave {claim_id}."
        run.taken.add(claim_id)
        # A context of its own makes the claim's trace separate from this run.
        report = Context().run(main.work, claim_id)
        print(report, flush=True)
        return report

    return [read_queue, write_todos, work_claim]


def run_queue(max_claims: int) -> str:
    """Work the queue, up to a number of claims, and return the summary."""
    run = Run(api.post("/api/runs", {"max_claims": max_claims})["run_id"], max_claims)
    agent = create_agent(
        model.chat_model(),
        tools=queue_tools(run),
        system_prompt=api.get("/api/instructions")["queue"],
        middleware=[model.retries(), finishing_check(run)],
    )
    try:
        result = agent.invoke(
            {"messages": [{"role": "user", "content": "Work the queue."}]},
            config={
                # One claim at a time, even if the model asks for several at once.
                "max_concurrency": 1,
                "recursion_limit": STEPS_TO_PLAN + STEPS_PER_CLAIM * max_claims,
            },
        )
        summary = result["messages"][-1].text or "The agent didn't write a summary."
    except Exception as error:
        summary = f"The run stopped early. {main.describe(error)}"
    api.post(f"/api/runs/{run.run_id}/finish", {"summary": summary})
    return summary

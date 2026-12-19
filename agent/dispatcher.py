"""The dispatcher: a graph with no model that works many claims at once.

Each claim has a claim agent, a thread and saved progress of its own. The dispatcher
saves nothing, so the next dispatch finishes what a stopped one left.
"""

from contextvars import Context
from typing import Any, TypedDict

from langgraph.errors import NodeError
from langgraph.graph import END, START, StateGraph
from langgraph.types import RetryPolicy, Send

from agent import api, main, model

# A claim that hits a rate limit or a timeout waits 4, 8, 16, 32 and 64 seconds.
ATTEMPTS = 6


class Dispatch(TypedDict):
    """What the dispatcher keeps for one run. How each claim ended is in the records."""

    run_id: int | None
    claims: list[str]


class Job(TypedDict):
    """What a worker is given."""

    run_id: int | None
    claim_id: str


def list_claims(state: Dispatch) -> Dispatch:
    """List the claims to work in this run, unless one was named."""
    if state["claims"]:
        return state
    claims = api.get(f"/api/runs/{state['run_id']}/claims")
    return {**state, "claims": [claim["claim_id"] for claim in claims]}


def fan_out(state: Dispatch) -> list[Send]:
    """Send each claim to a claim agent."""
    run_id = state["run_id"]
    return [
        Send("work_claim", Job(run_id=run_id, claim_id=claim_id))
        for claim_id in state["claims"]
    ]


def work_claim(state: Job) -> None:
    """Work one claim, and try it once more if it fails and goes back in the queue."""
    while True:
        # In a context of its own, the claim's graph and its trace are apart from ours.
        report = Context().run(main.work, state["claim_id"], state["run_id"])
        print(report.line, flush=True)
        if not (report.back_in_the_queue and state["run_id"]):
            return


def run(claims: Dispatch, agents: int) -> None:
    """Work a run's claims, or one named claim, with up to N claim agents at once."""
    handled: list[BaseException] = []

    def leave_in_progress(state: Job, error: NodeError) -> None:
        """Leave a claim for the next dispatch when its retries have run out."""
        handled.append(error.error)
        problem = main.describe(error.error)
        print(f"{state['claim_id']}: still in progress. {problem}", flush=True)

    retry = RetryPolicy(
        max_attempts=ATTEMPTS,
        initial_interval=model.RETRY_DELAY,
        retry_on=model.BUSY,
    )
    builder = StateGraph(Dispatch)
    builder.add_node("list_claims", list_claims)
    # LangGraph's types leave out the error that it gives a handler.
    handler: Any = leave_in_progress
    builder.add_node(
        "work_claim", work_claim, retry_policy=retry, error_handler=handler
    )
    builder.add_edge(START, "list_claims")
    builder.add_conditional_edges("list_claims", fan_out, ["work_claim"])
    builder.add_edge("work_claim", END)
    try:
        builder.compile().invoke(claims, {"max_concurrency": agents})
    except Exception as error:
        # LangGraph 1.2 raises a handled error again once every claim has been worked.
        if error not in handled:
            raise


def start(kind: str, settings: dict[str, Any]) -> None:
    """Record a new run, and work its claims."""
    run_id = api.post(f"/api/runs/{kind}", {**settings, **model.choice()})["run_id"]
    run({"run_id": run_id, "claims": []}, settings["agents"])
    for thread_id in api.post(f"/api/runs/{run_id}/finish", {}):
        main.clear(thread_id)


def dispatch(agents: int) -> None:
    """Work every claim left in progress and every waiting claim."""
    start("dispatches", {"agents": agents})


def evaluate(agents: int, claim_set: str, *, tiny: bool) -> None:
    """Work copies of a labelled set's claims, or of just its tiny ones."""
    settings = {"agents": agents, "claim_set": claim_set, "tiny": tiny}
    start("evaluations", settings)

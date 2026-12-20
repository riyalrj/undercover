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
from agent.main import Setup

# A claim that hits a rate limit or a timeout waits 4, 8, 16, 32 and 64 seconds.
ATTEMPTS = 6


class Dispatch(TypedDict):
    """What the dispatcher keeps for one run. How each claim ended is in the records."""

    claims: list[str]
    setup: Setup


class Job(TypedDict):
    """What a worker is given."""

    claim_id: str
    setup: Setup


def fan_out(state: Dispatch) -> list[Send]:
    """Send each claim to a claim agent."""
    setup = state["setup"]
    return [
        Send("work_claim", Job(claim_id=claim_id, setup=setup))
        for claim_id in state["claims"]
    ]


def work_claim(state: Job) -> None:
    """Work one claim, and try it once more if it fails and goes back in the queue."""
    claim_id, setup = state["claim_id"], state["setup"]
    while True:
        # In a context of its own, the claim's graph and its trace are apart from ours.
        report = Context().run(main.work, claim_id, setup)
        print(report.line, flush=True)
        if not (report.back_in_the_queue and setup.run_id):
            return


def run(claims: list[str], setup: Setup, agents: int) -> None:
    """Work some claims, with up to N claim agents at once."""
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
    # LangGraph's types leave out the error that it gives a handler.
    handler: Any = leave_in_progress
    builder.add_node(
        "work_claim", work_claim, retry_policy=retry, error_handler=handler
    )
    builder.add_conditional_edges(START, fan_out, ["work_claim"])
    builder.add_edge("work_claim", END)
    work = Dispatch(claims=claims, setup=setup)
    try:
        builder.compile().invoke(work, {"max_concurrency": agents})
    except Exception as error:
        # LangGraph 1.2 raises a handled error again once every claim has been worked.
        if error not in handled:
            raise


def work_run(run_id: int, agents: int, round_id: int | None = None) -> None:
    """Work the claims of a run, on the version of the configuration that it uses."""
    url = f"/api/runs/{run_id}"
    claims = [claim["claim_id"] for claim in api.get(f"{url}/claims")]
    run(claims, Setup(api.get(f"{url}/configuration"), run_id, round_id), agents)
    for thread_id in api.post(f"{url}/finish", {}):
        main.clear(thread_id)


def dispatch(agents: int) -> None:
    """Work every claim left in progress and every waiting claim."""
    run_id = api.post("/api/runs/dispatches", {"agents": agents})["run_id"]
    work_run(run_id, agents)


def evaluate(agents: int, claim_set: str, *, tiny: bool) -> None:
    """Work copies of a labelled set's claims, or of just its tiny ones."""
    settings = {"agents": agents, "claim_set": claim_set, "tiny": tiny}
    work_run(api.post("/api/runs/evaluations", settings)["run_id"], agents)

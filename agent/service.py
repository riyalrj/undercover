"""The agent's service: how the backend starts the agent's work and carries it on."""

import logging
import os
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager, contextmanager
from threading import Lock, Thread
from typing import Annotated, Literal

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import api, dispatcher, graph, improver, main, rounds

logger = logging.getLogger(__name__)
ROUND = "a round of the improver's work"


class Running:
    """The one thing that the agent may be doing: a dispatch, an evaluation or a round.

    A round lets go of it while it waits for a handler.
    """

    def __init__(self) -> None:
        """Start with nothing going."""
        self.lock = Lock()
        self.kind = ""

    def take(self, kind: str) -> None:
        """Start something, unless something is going."""
        if not self.lock.acquire(blocking=False):
            raise HTTPException(
                409,
                f"The agent is already working through {self.kind}."
                " Try again when it finishes.",
            )
        self.kind = kind


running = Running()


def stop_runs() -> None:
    """Mark a run that is still open as stopped, as soon as the backend is there.

    An evaluation's copies are never carried on, so their saved progress goes too.
    """
    while True:
        try:
            threads = api.post("/api/runs/stop", {})
            break
        except httpx.ConnectError:
            time.sleep(0.5)
    for thread_id in threads:
        main.clear(thread_id)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Get ready before the first request, so that a sign-off doesn't wait."""
    if os.getenv("DATABASE_URL"):
        graph.pool()
    stop_runs()
    yield
    if running.lock.locked():
        # Python would wait for every claim in the run. Their progress is saved.
        os._exit(0)


app = FastAPI(title="The UnderCover Agent", lifespan=lifespan)


class NewDispatch(BaseModel):
    """How many claim agents work at once."""

    agents: Annotated[int, Field(ge=1, le=25)]


class NewEvaluation(NewDispatch):
    """The labelled set to work, whole or just its tiny claims."""

    claim_set: Literal["evaluation", "held_out"]
    tiny: bool


class NewRound(BaseModel):
    """The handler who starts a round."""

    handler_id: str


class Answer(BaseModel):
    """A handler's answer to what the improver proposed."""

    number: int
    decision: Literal["approve", "reject"]
    reason: str
    handler_id: str


def in_background(work: Callable[[], None]) -> None:
    """Do what has been taken on, and then let go of it."""

    def run() -> None:
        try:
            work()
        except Exception:
            logger.exception("The run was stopped by an error.")
            stop_runs()
        finally:
            running.lock.release()

    Thread(target=run, daemon=True).start()


def start(kind: str, work: Callable[[], None]) -> None:
    """Start a run in the background, unless something is going."""
    running.take(kind)
    in_background(work)


@contextmanager
def recording() -> Iterator[None]:
    """Take a round on and record something first, or pass on why it was refused.

    It is recorded before the request is answered, so the dashboard can show it.
    """
    running.take(ROUND)
    try:
        yield
    except Exception as error:
        running.lock.release()
        if isinstance(error, api.Refused):
            raise HTTPException(409, str(error)) from error
        raise


@app.post("/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(new: NewDispatch) -> None:
    """Start a dispatch over the queue."""
    start("a dispatch", lambda: dispatcher.dispatch(new.agents))


@app.post("/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(new: NewEvaluation) -> None:
    """Start an evaluation over one of the labelled sets."""
    agents, claim_set = new.agents, new.claim_set
    start(
        "an evaluation", lambda: dispatcher.evaluate(agents, claim_set, tiny=new.tiny)
    )


@app.post("/rounds", operation_id="start_round", status_code=202)
def start_round(new: NewRound) -> None:
    """Start a round of the improver's."""
    with recording():
        client = rounds.start(new.handler_id)
    in_background(lambda: improver.begin(client))


@app.post(
    "/rounds/{round_id}/approval", operation_id="decide_proposal", status_code=202
)
def decide_proposal(round_id: int, answer: Answer) -> None:
    """Record a handler's answer to a proposal, and let the improver carry on."""
    client = rounds.Client(round_id)
    with recording():
        client.review(answer.model_dump())
    in_background(lambda: improver.carry_on(client, answer.decision, answer.reason))


def resume(claim_id: str) -> None:
    """Carry on with a signed-off claim, and print how it ended."""
    if report := main.resume(claim_id):
        print(report, flush=True)


@app.post("/claims/{claim_id}/resume", operation_id="resume_claim", status_code=202)
def resume_claim(claim_id: str, background: BackgroundTasks) -> None:
    """Pick up a claim that a handler has signed off."""
    background.add_task(resume, claim_id)

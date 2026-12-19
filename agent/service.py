"""The agent's service: it starts runs, and picks a claim up after a sign-off."""

import logging
import os
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from threading import Lock, Thread
from typing import Annotated, Literal

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException
from pydantic import BaseModel, Field

from agent import api, dispatcher, graph, main

logger = logging.getLogger(__name__)
# Held while a dispatch or an evaluation is going, so that there is only ever one.
running = Lock()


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
    if running.locked():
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


def start(work: Callable[[], None]) -> None:
    """Start a run in the background, unless one is going."""
    if not running.acquire(blocking=False):
        raise HTTPException(
            409,
            "The agent is already working through a dispatch or an evaluation."
            " You can start another when it finishes.",
        )

    def run() -> None:
        try:
            work()
        except Exception:
            logger.exception("The run was stopped by an error.")
        finally:
            stop_runs()  # A run that finished stays as it is.
            running.release()

    Thread(target=run, daemon=True).start()


@app.post("/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(new: NewDispatch) -> None:
    """Start a dispatch over the queue."""
    start(lambda: dispatcher.dispatch(new.agents))


@app.post("/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(new: NewEvaluation) -> None:
    """Start an evaluation over one of the labelled sets."""
    start(lambda: dispatcher.evaluate(new.agents, new.claim_set, tiny=new.tiny))


def resume(claim_id: str) -> None:
    """Carry on with a signed-off claim, and print how it ended."""
    if report := main.resume(claim_id):
        print(report, flush=True)


@app.post("/claims/{claim_id}/resume", operation_id="resume_claim", status_code=202)
def resume_claim(claim_id: str, background: BackgroundTasks) -> None:
    """Pick up a claim that a handler has signed off."""
    background.add_task(resume, claim_id)

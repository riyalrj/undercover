"""The agent's service, which picks a claim back up once a handler has signed it off."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI

from agent import graph, main


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Connect to the saved progress now, so that the first sign-off doesn't wait."""
    if os.getenv("DATABASE_URL"):
        graph.pool()
    yield


app = FastAPI(title="The UnderCover Agent", lifespan=lifespan)


def resume(claim_id: str) -> None:
    """Carry on with a signed-off claim, and print how it ended."""
    if report := main.resume(claim_id):
        print(report, flush=True)


@app.post("/claims/{claim_id}/resume", operation_id="resume_claim", status_code=202)
def resume_claim(claim_id: str, background: BackgroundTasks) -> None:
    """Pick up a claim that a handler has signed off."""
    background.add_task(resume, claim_id)

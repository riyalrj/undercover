"""Ask the agent's service to start a run, or to carry on with a claim."""

import logging
import os
from typing import Any

import httpx
from fastapi import HTTPException

logger = logging.getLogger(__name__)


def client() -> httpx.Client:
    """Return a client for the agent's service."""
    address = os.getenv("UNDERCOVER_AGENT", "http://127.0.0.1:8002")
    return httpx.Client(base_url=address, timeout=10)


def start(kind: str, settings: dict[str, Any]) -> None:
    """Ask the agent to start a run, and pass on its reason if it refuses."""
    try:
        with client() as agent:
            answer = agent.post(f"/{kind}", json=settings)
    except httpx.TransportError as error:
        problem = "The agent's service isn't running, so nothing was started."
        raise HTTPException(503, problem) from error
    if answer.is_client_error:
        raise HTTPException(answer.status_code, answer.json()["detail"])
    answer.raise_for_status()


def resume(claim_id: str) -> None:
    """Ask the agent to pay a claim. If it can't be reached, the next dispatch will."""
    try:
        with client() as agent:
            agent.post(f"/claims/{claim_id}/resume").raise_for_status()
    except httpx.HTTPError as error:
        logger.warning("%s waits for the next dispatch. %s", claim_id, error)

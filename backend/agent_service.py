"""Tell the agent's service when a claim can carry on."""

import logging
import os

import httpx

logger = logging.getLogger(__name__)


def client() -> httpx.Client:
    """Return a client for the agent's service."""
    address = os.getenv("UNDERCOVER_AGENT", "http://127.0.0.1:8002")
    return httpx.Client(base_url=address, timeout=10)


def resume(claim_id: str) -> None:
    """Ask the agent to pick up a claim. If it can't be reached, its next run will."""
    try:
        with client() as agent:
            agent.post(f"/claims/{claim_id}/resume").raise_for_status()
    except httpx.HTTPError as error:
        logger.warning("%s waits for the agent's next run. %s", claim_id, error)

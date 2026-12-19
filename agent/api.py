"""The claim agent's client for the backend, which is its only way to reach a claim.

It can call what it needs to work claims, and nothing that would show it a score, a
handler's own decision, a round of the improver's or a setting.
"""

import re
from functools import cache
from typing import Any

import httpx

BACKEND_URL = "http://127.0.0.1:8000"
CLAIM = "policy|customer|start|steps|work|payout|decision|failure|payment"
RUN = r"dispatches|evaluations|stop|\d+/(?:claims|configuration|finish)"
ALLOWED = re.compile(
    rf"/api/(?:claims/[\w-]+(?:/(?:{CLAIM}))?|documents/\w+/sections/-?\d+"
    rf"|configuration|runs/(?:{RUN}))"
)


class Refused(Exception):
    """The backend turned a request down, with the reason."""


@cache
def client() -> httpx.Client:
    """Return the client for the UnderCover backend that every claim agent shares.

    With many claims at once, a request can wait for one of the backend's connections
    to the database. The backend closes a connection to us after 5 idle seconds, so
    we let go of it first.
    """
    limits = httpx.Limits(max_keepalive_connections=25, keepalive_expiry=3)
    return httpx.Client(base_url=BACKEND_URL, timeout=60, limits=limits)


def request(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call the backend and return its reply."""
    if not ALLOWED.fullmatch(path):
        raise ValueError(f"The claim agent may not call {path}.")
    return send(method, path, body)


def send(method: str, path: str, body: dict[str, Any] | None) -> Any:
    """Send a request to the backend, and raise its reason if it refuses."""
    response = client().request(method, path, json=body)
    if response.is_client_error:
        raise Refused(str(response.json()["detail"]))
    response.raise_for_status()
    return response.json()


def get(path: str) -> Any:
    """Read something from the backend."""
    return request("GET", path)


def post(path: str, body: dict[str, Any]) -> Any:
    """Ask the backend to change something."""
    return request("POST", path, body)

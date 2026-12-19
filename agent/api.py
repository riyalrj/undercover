"""The backend's API, which is the agent's only way to reach a claim."""

from functools import cache
from typing import Any

import httpx

BACKEND_URL = "http://127.0.0.1:8000"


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

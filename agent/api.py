"""The backend's API, which is the agent's only way to reach a claim."""

from typing import Any

import httpx

BACKEND_URL = "http://127.0.0.1:8000"


class Refused(Exception):
    """The backend turned a request down, with the reason."""


def client() -> httpx.Client:
    """Return a client for the UnderCover backend."""
    return httpx.Client(base_url=BACKEND_URL, timeout=10)


def request(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    """Call the backend and return its reply."""
    with client() as backend:
        response = backend.request(method, path, json=body)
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

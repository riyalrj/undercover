"""The backend as the dashboard uses it, with more than the claim agent may see."""

from typing import Any

from agent import api


def get(path: str) -> Any:
    return api.send("GET", path, None)


def post(path: str, body: dict[str, Any]) -> Any:
    return api.send("POST", path, body)


def put(path: str, body: dict[str, Any]) -> Any:
    return api.send("PUT", path, body)

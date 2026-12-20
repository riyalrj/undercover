"""The improver's client for the backend, which is its only way to a round.

The claim agent has a client of its own, in `api.py`, that can't call any of this.
"""

from typing import Any

from agent import api


class Client:
    """What the improver and the service around it may ask about one round."""

    def __init__(self, round_id: int) -> None:
        """Take the round to work on."""
        self.round_id = round_id
        self.url = f"/api/rounds/{round_id}"

    def get(self) -> dict[str, Any]:
        """Return the round, with its settings, its recipe and how far it has got."""
        return api.send("GET", self.url, None)

    def results(self) -> dict[str, Any]:
        """Return how the current version is doing, and what may be changed."""
        return api.send("GET", f"{self.url}/results", None)

    def recipe_version(self) -> int:
        """Return the number of the newest recipe."""
        return api.send("GET", "/api/recipes", None)[0]["version"]

    def next_evaluation(self) -> int | None:
        """Start the next evaluation that the round needs, if it can afford it."""
        return api.send("POST", f"{self.url}/evaluations", None)["run_id"]

    def record_work(self, usage: dict[str, Any]) -> None:
        """Record what one of the improver's model calls used."""
        work = {
            "input_tokens": usage.get("prompt_tokens", 0),
            "output_tokens": usage.get("completion_tokens", 0),
            "cost": usage.get("cost") or 0,
        }
        api.send("POST", f"{self.url}/work", work)

    def propose(self, proposal: dict[str, Any]) -> None:
        """Record a proposal, which then waits for a handler."""
        api.send("POST", f"{self.url}/proposal", proposal)

    def review(self, answer: dict[str, Any]) -> None:
        """Record a handler's answer, which saves what they approved."""
        api.send("POST", f"{self.url}/review", answer)

    def verdict(self) -> dict[str, Any]:
        """Have our rule keep the new version or roll it back."""
        return api.send("POST", f"{self.url}/verdict", None)

    def finish(self, problem: str | None) -> None:
        """Close the round. One that a handler has stopped stays as it is."""
        api.send("POST", f"{self.url}/finish", {"problem": problem})


def start(handler_id: str) -> Client:
    """Start the record of a round."""
    started = api.send("POST", "/api/rounds/record", {"handler_id": handler_id})
    return Client(started["round_id"])

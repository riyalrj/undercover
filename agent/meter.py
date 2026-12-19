"""The time and the model cost of the agent's work on a claim."""

from time import monotonic
from typing import Any

from agent import api


class Meter:
    """Records the work on one claim as it happens, with the run it belongs to."""

    def __init__(self, claim_id: str, run_id: int | None) -> None:
        """Start the clock."""
        self.url = f"/api/claims/{claim_id}/work"
        self.run_id = run_id
        self.since = monotonic()

    def record(self, usage: dict[str, Any] | None = None) -> None:
        """Record the time since the last record, and what a model call used."""
        now = monotonic()
        seconds, self.since = now - self.since, now
        usage = usage or {}
        api.post(
            self.url,
            {
                "run_id": self.run_id,
                "seconds": seconds,
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
                "cost": usage.get("cost") or 0,
            },
        )

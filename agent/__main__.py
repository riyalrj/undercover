"""Work the queue, or one claim: uv run -m agent [CLM-1001]"""

import argparse
import sys
from typing import Any
from uuid import uuid4

from agent import api
from agent.main import run


def waiting() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    claims = api.get("/api/claims")
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def outcome(claim: dict[str, Any]) -> str:
    """Describe where a claim stands after a run."""
    if claim["outcome"] is None:
        return "no decision, so it is still in progress"
    decision = claim["outcome"]["decision"]
    if decision != "approve":
        return {"decline": "declined", "refer": "referred"}[decision]
    approved = f"approved ${claim['outcome']['payout']:,.2f}"
    if claim["status"] == "awaiting_sign_off":
        return f"{approved}, waiting for sign-off"
    return f"{approved}, {'paid' if claim['payment'] else 'not paid'}"


def main() -> None:
    """Work one claim if its id is given, or every waiting claim in queue order."""
    parser = argparse.ArgumentParser(prog="agent", description=main.__doc__)
    parser.add_argument("claim_id", nargs="?")
    claim_id = parser.parse_args().claim_id
    try:
        for each in [claim_id] if claim_id else waiting():
            run(each, str(uuid4()))
            print(f"{each}: {outcome(api.get(f'/api/claims/{each}'))}", flush=True)
    except api.Refused as refusal:
        sys.exit(str(refusal))


if __name__ == "__main__":
    main()

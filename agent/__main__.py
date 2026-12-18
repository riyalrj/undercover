"""Work the queue, or one claim: uv run -m agent [CLM-1001]"""

import argparse
import sys

from agent import api
from agent.main import work


def waiting() -> list[str]:
    """Return the ids of the waiting claims, in queue order."""
    claims = api.get("/api/claims")
    return [claim["claim_id"] for claim in claims if claim["status"] == "waiting"]


def main() -> None:
    """Work one claim if its id is given, or every waiting claim in queue order."""
    parser = argparse.ArgumentParser(prog="agent", description=main.__doc__)
    parser.add_argument("claim_id", nargs="?")
    claim_id = parser.parse_args().claim_id
    try:
        for each in [claim_id] if claim_id else waiting():
            print(work(each), flush=True)
    except api.Refused as refusal:
        sys.exit(str(refusal))


if __name__ == "__main__":
    main()

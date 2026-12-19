"""Work the queue, or one claim: uv run -m agent [CLM-1001] [--max-claims 5]"""

import argparse
import sys

from dotenv import load_dotenv

from agent import api
from agent.main import work
from agent.queue import recover, run_queue, waiting


def main() -> None:
    """Work the queue, or one claim if its id is given."""
    parser = argparse.ArgumentParser(prog="agent", description=main.__doc__)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("claim_id", nargs="?", help="work this claim alone")
    choice.add_argument("--max-claims", type=int, help="leave the rest waiting")
    options = parser.parse_args()
    try:
        recover(options.claim_id)
        if options.claim_id:
            print(work(options.claim_id))
        elif count := len(waiting()):
            print(run_queue(min(options.max_claims or count, count)))
        else:
            print("No claims are waiting.")
    except api.Refused as refusal:
        sys.exit(str(refusal))


if __name__ == "__main__":
    load_dotenv(override=True)
    main()

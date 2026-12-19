"""Work one claim: uv run -m agent CLM-1001"""

import argparse
import signal
import sys

from dotenv import load_dotenv

from agent import api, dispatcher
from agent.main import current_setup, start


def main() -> None:
    """Work one claim: a waiting one, one left partway or one left for a handler."""
    parser = argparse.ArgumentParser(prog="agent", description=main.__doc__)
    parser.add_argument("claim_id", help="the claim's id, such as CLM-1001")
    claim_id = parser.parse_args().claim_id
    try:
        start(claim_id)
    except api.Refused as refusal:
        sys.exit(str(refusal))
    dispatcher.run([claim_id], current_setup(), agents=1)


if __name__ == "__main__":
    load_dotenv(override=True)
    # Ctrl-C stops the agent at once, where Python would wait for the current claim
    # to finish. Its progress is saved, so naming the claim again carries on from there.
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    main()

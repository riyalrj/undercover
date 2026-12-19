"""Load the business's records and put every claim back in the queue."""

import json
from typing import Any

from sqlalchemy import delete, insert, inspect, table
from sqlalchemy.schema import CreateSchema

from backend import configurations, settings
from backend.database import (
    ROOT,
    SCHEMA,
    answers,
    claims,
    held_out_claims,
    records,
    tables,
    transaction,
)
from backend.models import NewSettings

# Where the agent saves its progress, on Supabase.
PROGRESS = {"checkpoints", "checkpoint_blobs", "checkpoint_writes"}


def read(name: str) -> Any:
    """Read one of the business's JSON files."""
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def seed() -> int:
    """Rebuild the database and return the number of claims waiting."""
    queue = read("claims.json")
    plans = read("plans.json")
    sources = [
        ("policy", "policy_id", read("policies.json")),
        ("customer", "customer_id", read("customers.json")),
        ("plan", "plan", plans["plans"]),
        ("add_on", "add_on", plans["add_ons"]),
        ("handler", "handler_id", read("handlers.json")),
    ]
    labels = [
        ("evaluation", read("evals/decisions.json")),
        ("held_out", read("evals/held_out_decisions.json")),
    ]
    limit = read("company.json")["payout_approval_limit"]
    first_settings = NewSettings(
        payout_approval_limit=limit, **read("improvement.json")
    )
    with transaction() as db:
        if db.dialect.name == "postgresql":
            db.execute(CreateSchema(SCHEMA, if_not_exists=True))
        for name in PROGRESS.intersection(inspect(db).get_table_names()):
            db.execute(delete(table(name)))
        tables.drop_all(db)
        tables.create_all(db)
        for where, filed in (
            (claims, queue),
            (held_out_claims, read("evals/held_out_claims.json")),
        ):
            db.execute(
                insert(where),
                [{"claim_id": claim["claim_id"], "filed": claim} for claim in filed],
            )
        db.execute(
            insert(answers),
            [
                {
                    "claim_set": claim_set,
                    **{
                        name: answer[name]
                        for name in ("claim_id", "tiny", "decision", "payout")
                    },
                }
                for claim_set, decisions in labels
                for answer in decisions
            ],
        )
        db.execute(
            insert(records),
            [
                {"kind": kind, "id": row[key], "record": row}
                for kind, key, rows in sources
                for row in rows
            ],
        )
        settings.change(db, first_settings, None)
        configurations.add_first(db)
    return len(queue)


if __name__ == "__main__":
    print(f"{seed()} claims waiting")

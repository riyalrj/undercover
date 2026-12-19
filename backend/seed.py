"""Load the business's records and put every claim back in the queue."""

import json
from typing import Any

from sqlalchemy import insert
from sqlalchemy.schema import CreateSchema

from backend.database import (
    ROOT,
    SCHEMA,
    claims,
    records,
    settings,
    tables,
    transaction,
)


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
    limit = read("company.json")["payout_approval_limit"]
    with transaction() as db:
        if db.dialect.name == "postgresql":
            db.execute(CreateSchema(SCHEMA, if_not_exists=True))
        tables.drop_all(db)
        tables.create_all(db)
        db.execute(
            insert(claims),
            [{"claim_id": claim["claim_id"], "filed": claim} for claim in queue],
        )
        db.execute(
            insert(records),
            [
                {"kind": kind, "id": row[key], "record": row}
                for kind, key, rows in sources
                for row in rows
            ],
        )
        db.execute(insert(settings).values(payout_approval_limit=limit))
    return len(queue)


if __name__ == "__main__":
    print(f"{seed()} claims waiting")

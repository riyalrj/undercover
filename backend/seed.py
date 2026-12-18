"""Load the business's records and put every claim back in the queue."""

import json
from typing import Any

from backend.database import ROOT, TABLES, transaction


def read(name: str) -> Any:
    """Read one of the business's JSON files."""
    return json.loads((ROOT / "data" / name).read_text(encoding="utf-8"))


def seed() -> int:
    """Rebuild the database and return the number of claims waiting."""
    claims = read("claims.json")
    plans = read("plans.json")
    records = [
        ("policy", "policy_id", read("policies.json")),
        ("customer", "customer_id", read("customers.json")),
        ("plan", "plan", plans["plans"]),
        ("add_on", "add_on", plans["add_ons"]),
        ("handler", "handler_id", read("handlers.json")),
    ]
    with transaction() as db:
        for table, columns in TABLES.items():
            db.execute(f"DROP TABLE IF EXISTS {table}")
            db.execute(f"CREATE TABLE {table} ({columns})")
        db.executemany(
            "INSERT INTO claims (claim_id, filed) VALUES (?, ?)",
            [(claim["claim_id"], json.dumps(claim)) for claim in claims],
        )
        db.executemany(
            "INSERT INTO records VALUES (?, ?, ?)",
            [
                (kind, row[key], json.dumps(row))
                for kind, key, rows in records
                for row in rows
            ],
        )
        db.execute(
            "INSERT INTO settings VALUES (?)",
            (read("company.json")["payout_approval_limit"],),
        )
    return len(claims)


if __name__ == "__main__":
    print(f"{seed()} claims waiting")

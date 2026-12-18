"""Read the claims and the records behind them."""

import json
import sqlite3
from typing import Any

from fastapi import HTTPException

from backend.models import (
    Claim,
    ClaimSummary,
    Customer,
    Handler,
    Outcome,
    Payment,
    Policy,
    SignOff,
)


def claim_row(db: sqlite3.Connection, claim_id: str) -> dict[str, Any]:
    """Return a claim as filed, with where it stands, or a 404 if there isn't one."""
    row = db.execute("SELECT * FROM claims WHERE claim_id = ?", (claim_id,)).fetchone()
    if row is None:
        raise HTTPException(404, f"There is no claim {claim_id}.")
    return {**json.loads(row["filed"]), **dict(row)}


def record(db: sqlite3.Connection, kind: str, record_id: str) -> dict[str, Any]:
    """Return one of the business's records, or a 404 if there isn't one."""
    row = db.execute(
        "SELECT record FROM records WHERE kind = ? AND id = ?", (kind, record_id)
    ).fetchone()
    if row is None:
        raise HTTPException(404, f"There is no {kind} {record_id}.")
    return json.loads(row["record"])


def list_claims(db: sqlite3.Connection) -> list[ClaimSummary]:
    """Return every claim in queue order."""
    rows = db.execute("""
        SELECT claims.*, records.record ->> 'name' AS customer_name
        FROM claims
        JOIN records ON kind = 'customer' AND id = claims.filed ->> 'customer_id'
        ORDER BY claim_id
    """)
    return [
        ClaimSummary.model_validate({**json.loads(row["filed"]), **dict(row)})
        for row in rows
    ]


def get_claim(db: sqlite3.Connection, claim_id: str) -> Claim:
    """Return a claim in full, with its decision, sign-off and payment."""
    claim = claim_row(db, claim_id)
    outcome = sign_off = payment = None
    if claim["decided_at"]:
        outcome = Outcome.model_validate(claim)
    if claim["signed_off_at"]:
        handler = record(db, "handler", claim["signed_off_by"])
        sign_off = SignOff(
            handler_name=handler["name"], signed_off_at=claim["signed_off_at"]
        )
    if claim["paid_at"]:
        payment = Payment(amount=claim["paid_amount"], paid_at=claim["paid_at"])
    return Claim.model_validate(
        {**claim, "outcome": outcome, "sign_off": sign_off, "payment": payment}
    )


def get_policy(db: sqlite3.Connection, claim_id: str) -> Policy:
    """Return the policy a claim is made on."""
    policy = record(db, "policy", claim_row(db, claim_id)["policy_id"])
    return Policy.model_validate(
        {
            **policy,
            "plan": record(db, "plan", policy["plan"]),
            "add_ons": [record(db, "add_on", add_on) for add_on in policy["add_ons"]],
        }
    )


def get_customer(db: sqlite3.Connection, claim_id: str) -> Customer:
    """Return the customer who made a claim."""
    customer = record(db, "customer", claim_row(db, claim_id)["customer_id"])
    return Customer.model_validate(customer)


def list_handlers(db: sqlite3.Connection) -> list[Handler]:
    """Return the claims handlers."""
    rows = db.execute("SELECT record FROM records WHERE kind = 'handler' ORDER BY id")
    return [Handler.model_validate_json(row["record"]) for row in rows]

"""Work a claim: start it, decide it, pay it, sign it off, or record that it failed.

Each function runs inside one transaction, so a rule and the write it protects
can't be separated by another request.
"""

import sqlite3
from datetime import UTC, datetime
from typing import Any, NoReturn

from fastapi import HTTPException

from backend.models import NewDecision, NewStep, Step
from backend.records import claim_row, record

# A claim that fails this many times is left for a handler.
MAX_FAILURES = 2


def now() -> str:
    """Return the time in UTC."""
    return datetime.now(UTC).isoformat(timespec="seconds")


def refuse(reason: str) -> NoReturn:
    """Turn down a request that breaks a rule."""
    raise HTTPException(409, reason)


def approval_limit(db: sqlite3.Connection) -> float:
    """Return the largest payout that needs no sign-off."""
    return db.execute("SELECT payout_approval_limit FROM settings").fetchone()[0]


def start(db: sqlite3.Connection, claim_id: str, thread_id: str) -> None:
    """Start a claim that is waiting or was left for a handler."""
    claim = claim_row(db, claim_id)
    status = claim["status"]
    if status == "in_progress":
        refuse("This claim is already in progress.")
    if status not in {"waiting", "needs_handler"}:
        refuse("This claim has already been decided.")
    if claim["failures"]:
        add_step(db, claim_id, NewStep(title="Trying again", detail=""))
    db.execute(
        "UPDATE claims SET status = 'in_progress', thread_id = ? WHERE claim_id = ?",
        (thread_id, claim_id),
    )


def add_step(db: sqlite3.Connection, claim_id: str, step: NewStep) -> None:
    """Add a step to the record of the agent's work."""
    claim_row(db, claim_id)
    db.execute(
        "INSERT INTO steps (claim_id, title, detail, created_at) VALUES (?, ?, ?, ?)",
        (claim_id, step.title, step.detail, now()),
    )


def fail(db: sqlite3.Connection, claim_id: str, reason: str) -> None:
    """Put a failed claim back in the queue, or leave it for a handler."""
    claim = claim_row(db, claim_id)
    if claim["status"] != "in_progress":
        refuse("Only a claim in progress can fail.")
    failures = claim["failures"] + 1
    if failures < MAX_FAILURES:
        status, title = "waiting", "Couldn't finish, so back in the queue"
    else:
        status, title = "needs_handler", "Couldn't finish, so left for a handler"
    add_step(db, claim_id, NewStep(title=title, detail=reason))
    db.execute(
        "UPDATE claims SET status = ?, failures = ? WHERE claim_id = ?",
        (status, failures, claim_id),
    )


def list_steps(db: sqlite3.Connection, claim_id: str) -> list[Step]:
    """Return the agent's steps on a claim, oldest first."""
    claim_row(db, claim_id)
    rows = db.execute(
        "SELECT * FROM steps WHERE claim_id = ? ORDER BY step_id", (claim_id,)
    )
    return [Step.model_validate(dict(row)) for row in rows]


def decide(db: sqlite3.Connection, claim_id: str, new: NewDecision) -> None:
    """Record the decision. A payout over the limit waits for a handler's sign-off."""
    if claim_row(db, claim_id)["status"] != "in_progress":
        refuse("Only a claim in progress can be decided, and only once.")
    over_limit = new.payout > approval_limit(db)
    db.execute(
        """UPDATE claims SET status = ?, reason = ?, policy_section = ?,
        decision = ?, payout = ?, decided_at = ? WHERE claim_id = ?""",
        (
            "awaiting_sign_off" if over_limit else "decided",
            new.reason,
            new.policy_section,
            new.decision,
            new.payout,
            now(),
            claim_id,
        ),
    )


def check_payment(db: sqlite3.Connection, claim: dict[str, Any], amount: float) -> None:
    """Refuse a payment that breaks a rule."""
    if claim["decision"] != "approve":
        refuse("Only an approved claim can be paid.")
    limit = approval_limit(db)
    if claim["payout"] > limit and not claim["signed_off_at"]:
        refuse(
            f"Payment blocked. The payout is over ${limit:,.2f}, "
            "so it waits until a handler signs off."
        )
    if claim["paid_at"]:
        refuse("This claim has already been paid.")
    if amount != claim["payout"]:
        refuse(f"The payment must be the approved payout, ${claim['payout']:,.2f}.")


def pay(db: sqlite3.Connection, claim_id: str, amount: float) -> None:
    """Record the payment of an approved claim. This is the only way to pay one."""
    check_payment(db, claim_row(db, claim_id), amount)
    db.execute(
        "UPDATE claims SET paid_amount = ?, paid_at = ? WHERE claim_id = ?",
        (amount, now(), claim_id),
    )


def sign_off(db: sqlite3.Connection, claim_id: str, handler_id: str) -> None:
    """Sign off a payout over the limit, and pay it."""
    claim = claim_row(db, claim_id)
    handler = record(db, "handler", handler_id)
    if claim["status"] != "awaiting_sign_off":
        refuse("This claim isn't waiting for sign-off.")
    if not handler["can_approve_over_limit"]:
        refuse(f"{handler['name']} can't sign off payouts over the limit.")
    db.execute(
        """UPDATE claims SET status = 'decided', signed_off_by = ?, signed_off_at = ?
        WHERE claim_id = ?""",
        (handler_id, now(), claim_id),
    )
    pay(db, claim_id, claim["payout"])

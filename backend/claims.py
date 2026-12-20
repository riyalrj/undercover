"""Work a claim: start it, decide it, pay it, sign it off, or record that it failed.

Each change runs inside one transaction that locks the claim, so a rule and the
write it protects can't be separated by another request. The agent can repeat a
step after a restart, so a decision or a payment sent again counts as done.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Connection, insert, select, update

from backend import rounds, settings
from backend.database import claims, now, steps, work
from backend.models import Claim, Handler, NewDecision, NewStep, NewWork, Step
from backend.records import CLAIM, claim_row, to_claim
from backend.refusals import refuse

# A claim that fails this many times is left for a handler.
MAX_FAILURES = 2


def save(db: Connection, claim_id: str, **changes: Any) -> Claim:
    """Save where a claim now stands, and return it."""
    change = update(claims).where(claims.c.claim_id == claim_id).values(**changes)
    row = db.execute(change.returning(*CLAIM)).mappings().one()
    return to_claim({**row["filed"], **row})


def start(db: Connection, claim_id: str, thread_id: str) -> Claim:
    """Start a claim that is waiting or was left for a handler."""
    claim = claim_row(db, claim_id, lock=True)
    status = claim["status"]
    if status == "in_progress":
        refuse("This claim is already in progress.")
    if status not in {"waiting", "needs_handler"}:
        refuse("This claim has already been decided.")
    if claim["evaluation_id"]:
        rounds.check_start(db, claim["evaluation_id"])
    if claim["failures"]:
        add_steps(db, claim_id, [NewStep(title="Trying again", detail="")])
    return save(db, claim_id, status="in_progress", thread_id=thread_id)


def add_steps(db: Connection, claim_id: str, new: list[NewStep]) -> None:
    """Add to the record of the agent's work, in one trip to the database.

    The same trip finds out whether the claim's round is over. The steps in hand are
    still kept, as their cost is, but the refusal stops the agent there.
    """
    stage = rounds.stage_of(claim_id)
    at = {"claim_id": claim_id, "created_at": now()}
    rows = [{**at, **step.model_dump()} for step in new]
    query = insert(steps).values(rows).returning(stage) if rows else select(stage)
    if db.execute(query).scalars().first() in rounds.OVER:
        refuse("This claim's round is over.")


def record_work(db: Connection, claim_id: str, new: NewWork) -> None:
    """Record the time and the cost of a stretch of the agent's work."""
    started = datetime.now(UTC) - timedelta(seconds=new.seconds)
    stretch = {"claim_id": claim_id, **new.model_dump()}
    stretch["started_at"] = started.isoformat(timespec="milliseconds")
    db.execute(insert(work).values(stretch))


def fail(db: Connection, claim_id: str, reason: str) -> Claim:
    """Put a failed claim back in the queue, or leave it for a handler."""
    claim = claim_row(db, claim_id, lock=True)
    if claim["status"] != "in_progress" or claim["decided_at"]:
        refuse("Only a claim in progress with no decision can fail.")
    failures = claim["failures"] + 1
    if failures < MAX_FAILURES:
        status, title = "waiting", "Couldn't finish, so back in the queue"
    else:
        status, title = "needs_handler", "Couldn't finish, so left for a handler"
    add_steps(db, claim_id, [NewStep(title=title, detail=reason)])
    return save(db, claim_id, status=status, failures=failures)


def list_steps(db: Connection, claim_id: str) -> list[Step]:
    """Return the agent's steps on a claim, oldest first."""
    claim_row(db, claim_id)
    rows = db.execute(
        select(steps).where(steps.c.claim_id == claim_id).order_by(steps.c.step_id)
    )
    return [Step.model_validate(dict(row)) for row in rows.mappings()]


def decide(db: Connection, claim_id: str, new: NewDecision) -> Claim:
    """Record the decision. An approval isn't finished until it has been paid."""
    claim = claim_row(db, claim_id, lock=True)
    if claim["decided_at"]:
        if (new.decision, new.payout) == (claim["decision"], claim["payout"]):
            return to_claim(claim)
        refuse("This claim already has a different decision.")
    if claim["status"] != "in_progress":
        refuse("Only a claim in progress can be decided.")
    limit = settings.get(db).payout_approval_limit
    if new.decision != "approve":
        status = "decided"
    elif new.payout > limit:
        status = "awaiting_sign_off"
    else:
        status = "in_progress"
    return save(
        db,
        claim_id,
        status=status,
        decided_at=now(),
        approval_limit=limit,
        **new.model_dump(),
    )


def check_payment(claim: dict[str, Any], amount: float) -> None:
    """Refuse a payment that breaks a rule."""
    if claim["decision"] != "approve":
        refuse("Only an approved claim can be paid.")
    if not claim["signed_off_at"] and claim["payout"] > claim["approval_limit"]:
        refuse(
            f"Payment blocked. The payout is over ${claim['approval_limit']:,.2f}, "
            "so it waits until a handler signs off."
        )
    if amount != claim["payout"]:
        refuse(f"The payment must be the approved payout, ${claim['payout']:,.2f}.")


def pay(db: Connection, claim_id: str, amount: float) -> Claim:
    """Record the payment of an approved claim. This is the only way to pay one."""
    claim = claim_row(db, claim_id, lock=True)
    check_payment(claim, amount)
    if claim["paid_at"]:
        return to_claim(claim)
    return save(db, claim_id, status="decided", paid_amount=amount, paid_at=now())


def sign_off(db: Connection, claim_id: str, handler: Handler) -> Claim:
    """Sign off a payout over the limit, which leaves it for the agent to pay."""
    claim = claim_row(db, claim_id, lock=True)
    if claim["copy_of"]:
        refuse("This is an evaluation's copy of a claim, so it can't be signed off.")
    if claim["status"] != "awaiting_sign_off":
        refuse("This claim isn't waiting for sign-off.")
    return save(
        db,
        claim_id,
        status="in_progress",
        signed_off_by=handler.handler_id,
        signed_off_at=now(),
    )

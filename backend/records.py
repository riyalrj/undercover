"""Read the claims and the records behind them."""

from typing import Any, NoReturn

from fastapi import HTTPException
from sqlalchemy import ColumnElement, Connection, select

from backend.database import claims, records, settings
from backend.models import (
    Claim,
    ClaimSummary,
    CopyOf,
    Customer,
    Handler,
    Outcome,
    Payment,
    Policy,
    SignOff,
)

# A claim's columns, with the name of the handler who signed it off.
CLAIM = (
    *claims.c,
    select(records.c.record["name"].as_string())
    .where(records.c.kind == "handler", records.c.id == claims.c.signed_off_by)
    .scalar_subquery()
    .label("handler_name"),
)


def no_claim(claim_id: str) -> NoReturn:
    """Say that there is no such claim."""
    raise HTTPException(404, f"There is no claim {claim_id}.")


def claim_row(db: Connection, claim_id: str, *, lock: bool = False) -> dict[str, Any]:
    """Return a claim as filed, with where it stands, or a 404 if there isn't one.

    A locked claim can't be changed by another request until this one has finished.
    """
    query = select(*CLAIM).where(claims.c.claim_id == claim_id)
    if lock:
        query = query.with_for_update(of=claims)
    row = db.execute(query).mappings().one_or_none()
    if row is None:
        no_claim(claim_id)
    return {**row["filed"], **row}


def to_claim(claim: dict[str, Any]) -> Claim:
    """Build a claim from its row, with its decision, sign-off and payment."""
    outcome = sign_off = payment = copy_of = None
    if claim["decided_at"]:
        outcome = Outcome.model_validate(claim)
    if claim["signed_off_at"]:
        sign_off = SignOff.model_validate(claim)
    if claim["paid_at"]:
        payment = Payment(amount=claim["paid_amount"], paid_at=claim["paid_at"])
    if claim["copy_of"]:
        copy_of = CopyOf(
            claim_id=claim["copy_of"], evaluation_id=claim["evaluation_id"]
        )
    return Claim.model_validate(
        {
            **claim,
            "outcome": outcome,
            "sign_off": sign_off,
            "payment": payment,
            "copy_of": copy_of,
        }
    )


def record(db: Connection, kind: str, record_id: str) -> dict[str, Any]:
    """Return one of the business's records, or a 404 if there isn't one."""
    found = db.execute(
        select(records.c.record).where(
            records.c.kind == kind, records.c.id == record_id
        )
    ).scalar_one_or_none()
    if found is None:
        raise HTTPException(404, f"There is no {kind} {record_id}.")
    return found


def approval_limit(db: Connection) -> float:
    """Return the largest payout that needs no sign-off."""
    return db.execute(select(settings.c.payout_approval_limit)).scalar_one()


def list_claims(db: Connection) -> list[ClaimSummary]:
    """Return every claim in queue order, without the evaluations' copies."""
    customer_id = claims.c.filed["customer_id"].as_string()
    rows = db.execute(
        select(claims, records.c.record["name"].as_string().label("customer_name"))
        .join(records, (records.c.kind == "customer") & (records.c.id == customer_id))
        .where(claims.c.copy_of.is_(None))
        .order_by(claims.c.claim_id)
    ).mappings()
    return [ClaimSummary.model_validate({**row["filed"], **row}) for row in rows]


def get_claim(db: Connection, claim_id: str) -> Claim:
    """Return a claim in full, with its decision, sign-off and payment."""
    return to_claim(claim_row(db, claim_id))


def behind(claim_id: str, kind: str) -> ColumnElement[bool]:
    """Match the policy or the customer that a claim names."""
    named = select(claims.c.filed[f"{kind}_id"].as_string())
    named = named.where(claims.c.claim_id == claim_id).scalar_subquery()
    return (records.c.kind == kind) & (records.c.id == named)


def get_policy(db: Connection, claim_id: str) -> Policy:
    """Return the policy a claim is made on, with every plan and add-on in one query."""
    terms = records.c.kind.in_(["plan", "add_on"])
    rows = db.execute(select(records).where(behind(claim_id, "policy") | terms)).all()
    policy = next((row.record for row in rows if row.kind == "policy"), None)
    if policy is None:
        no_claim(claim_id)
    by_id = {row.id: row.record for row in rows}
    return Policy.model_validate(
        {
            **policy,
            "plan": by_id[policy["plan"]],
            "add_ons": [by_id[add_on] for add_on in policy["add_ons"]],
        }
    )


def get_customer(db: Connection, claim_id: str) -> Customer:
    """Return the customer who made a claim."""
    query = select(records.c.record).where(behind(claim_id, "customer"))
    customer = db.execute(query).scalar_one_or_none()
    if customer is None:
        no_claim(claim_id)
    return Customer.model_validate(customer)


def list_handlers(db: Connection) -> list[Handler]:
    """Return the claims handlers."""
    rows = db.execute(
        select(records.c.record)
        .where(records.c.kind == "handler")
        .order_by(records.c.id)
    )
    return [Handler.model_validate(row) for row in rows.scalars()]

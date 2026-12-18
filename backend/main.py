"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend import claims, documents, records
from backend.database import ROOT, connect, is_empty, transaction
from backend.models import (
    Claim,
    ClaimSummary,
    Customer,
    DocumentName,
    Handler,
    Instructions,
    NewDecision,
    NewFailure,
    NewPayment,
    NewRun,
    NewSignOff,
    NewStep,
    Policy,
    Section,
    Step,
)
from backend.seed import seed


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Fill an empty database before the first request."""
    if is_empty():
        seed()
    yield


app = FastAPI(title="UnderCover", lifespan=lifespan)


@app.get("/api/health", operation_id="health")
def health() -> dict[str, str]:
    """Check that the backend is running."""
    return {"status": "ok"}


@app.get("/api/claims", operation_id="list_claims")
def list_claims() -> list[ClaimSummary]:
    """List every claim in queue order, with where it stands."""
    with connect() as db:
        return records.list_claims(db)


@app.get("/api/claims/{claim_id}", operation_id="get_claim")
def get_claim(claim_id: str) -> Claim:
    """Get a claim in full, with its decision, sign-off and payment."""
    with connect() as db:
        return records.get_claim(db, claim_id)


@app.get(
    "/api/claims/{claim_id}/policy",
    operation_id="get_policy",
    response_model_exclude_none=True,
)
def get_policy(claim_id: str) -> Policy:
    """Get the policy a claim is made on, with its plan's limits and its add-ons."""
    with connect() as db:
        return records.get_policy(db, claim_id)


@app.get("/api/claims/{claim_id}/customer", operation_id="get_customer")
def get_customer(claim_id: str) -> Customer:
    """Get the name and claim history of the customer who made a claim."""
    with connect() as db:
        return records.get_customer(db, claim_id)


@app.get("/api/handlers", operation_id="list_handlers")
def list_handlers() -> list[Handler]:
    """List the claims handlers."""
    with connect() as db:
        return records.list_handlers(db)


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, run: NewRun) -> Claim:
    """Start work on a claim that is waiting or was left for a handler."""
    with transaction() as db:
        claims.start(db, claim_id, run.thread_id)
        return records.get_claim(db, claim_id)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[Step]:
    """List the agent's steps on a claim, oldest first."""
    with connect() as db:
        return claims.list_steps(db, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="add_step", status_code=201)
def add_step(claim_id: str, step: NewStep) -> None:
    """Add a step to the record of the agent's work on a claim."""
    with transaction() as db:
        claims.add_step(db, claim_id, step)


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, decision: NewDecision) -> Claim:
    """Approve, decline or refer a claim in progress."""
    with transaction() as db:
        claims.decide(db, claim_id, decision)
        return records.get_claim(db, claim_id)


@app.post("/api/claims/{claim_id}/failure", operation_id="fail_claim")
def fail_claim(claim_id: str, failure: NewFailure) -> Claim:
    """Put a claim that failed back in the queue, or leave it for a handler."""
    with transaction() as db:
        claims.fail(db, claim_id, failure.reason)
        return records.get_claim(db, claim_id)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: NewPayment) -> Claim:
    """Pay an approved claim its payout, unless it is waiting for sign-off."""
    with transaction() as db:
        claims.pay(db, claim_id, payment.amount)
        return records.get_claim(db, claim_id)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(claim_id: str, sign_off: NewSignOff) -> Claim:
    """Sign off a payout over the limit and pay it."""
    with transaction() as db:
        claims.sign_off(db, claim_id, sign_off.handler_id)
        return records.get_claim(db, claim_id)


@app.get(
    "/api/documents/{document}/sections/{number}",
    operation_id="get_section",
)
def get_section(document: DocumentName, number: int) -> Section:
    """Get one section of the policy wording or the claims manual."""
    return documents.get_section(document, number)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions, which end with the documents' contents."""
    instructions = (ROOT / "backend" / "instructions" / "claim.md").read_text("utf-8")
    return Instructions(instructions=instructions + documents.contents())

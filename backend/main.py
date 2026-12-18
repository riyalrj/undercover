"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend import records
from backend.database import connect, is_empty
from backend.models import Claim, ClaimSummary, Customer, Handler, Policy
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

"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI

from backend import (
    agent_service,
    claims,
    documents,
    evaluations,
    payout,
    records,
    runs,
)
from backend.database import ROOT, connect, is_empty, transaction
from backend.models import (
    Claim,
    ClaimSummary,
    Customer,
    Dispatch,
    DocumentName,
    Evaluation,
    EvaluationSummary,
    Handler,
    Instructions,
    NewDecision,
    NewDispatch,
    NewEvaluation,
    NewFailure,
    NewPayment,
    NewPayout,
    NewRun,
    NewStart,
    NewSteps,
    NewWork,
    Payout,
    Policy,
    RunClaim,
    Section,
    StartDispatch,
    StartEvaluation,
    Step,
)
from backend.seed import seed
from backend.sign_in import Senior, SignedIn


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


@app.get("/api/me", operation_id="get_me")
def get_me(handler: SignedIn) -> Handler:
    """Get the handler who is signed in, with what they may do."""
    return handler


@app.post("/api/claims/{claim_id}/start", operation_id="start_claim")
def start_claim(claim_id: str, start: NewStart) -> Claim:
    """Start work on a claim that is waiting or was left for a handler."""
    with transaction() as db:
        return claims.start(db, claim_id, start.thread_id)


@app.get("/api/claims/{claim_id}/steps", operation_id="list_steps")
def list_steps(claim_id: str) -> list[Step]:
    """List the agent's steps on a claim, oldest first."""
    with connect() as db:
        return claims.list_steps(db, claim_id)


@app.post("/api/claims/{claim_id}/steps", operation_id="add_steps", status_code=201)
def add_steps(claim_id: str, new: NewSteps) -> None:
    """Add steps to the record of the agent's work on a claim."""
    with connect() as db:
        claims.add_steps(db, claim_id, new.steps)


@app.post("/api/claims/{claim_id}/work", operation_id="record_work", status_code=201)
def record_work(claim_id: str, work: NewWork) -> None:
    """Record the time, the tokens and the cost of some of the agent's work."""
    with connect() as db:
        claims.record_work(db, claim_id, work)


@app.post("/api/claims/{claim_id}/payout", operation_id="work_out_payout")
def work_out_payout(claim_id: str, covered: NewPayout) -> Payout:
    """Work out the payout on a claim from the lines that the policy covers."""
    with connect() as db:
        policy = records.get_policy(db, claim_id)
        return payout.work_out(policy, covered, records.approval_limit(db))


@app.post("/api/claims/{claim_id}/decision", operation_id="decide_claim")
def decide_claim(claim_id: str, decision: NewDecision) -> Claim:
    """Approve, decline or refer a claim in progress."""
    with transaction() as db:
        return claims.decide(db, claim_id, decision)


@app.post("/api/claims/{claim_id}/failure", operation_id="fail_claim")
def fail_claim(claim_id: str, failure: NewFailure) -> Claim:
    """Put a claim that failed back in the queue, or leave it for a handler."""
    with transaction() as db:
        return claims.fail(db, claim_id, failure.reason)


@app.post("/api/claims/{claim_id}/payment", operation_id="pay_claim")
def pay_claim(claim_id: str, payment: NewPayment) -> Claim:
    """Pay an approved claim its payout, unless it is waiting for sign-off."""
    with transaction() as db:
        return claims.pay(db, claim_id, payment.amount)


@app.post("/api/claims/{claim_id}/sign-off", operation_id="sign_off_claim")
def sign_off_claim(
    claim_id: str, handler: Senior, background: BackgroundTasks
) -> Claim:
    """Sign off a payout over the limit, so that the agent can pay it."""
    with transaction() as db:
        claim = claims.sign_off(db, claim_id, handler)
    background.add_task(agent_service.resume, claim_id)
    return claim


@app.get("/api/documents/{document}/sections/{number}", operation_id="get_section")
def get_section(document: DocumentName, number: int) -> Section:
    """Get one section of the policy wording or the claims manual."""
    return documents.get_section(document, number)


@app.get("/api/instructions", operation_id="get_instructions")
def get_instructions() -> Instructions:
    """Get the agent's instructions for working a claim."""
    text = (ROOT / "backend" / "instructions" / "claim.md").read_text("utf-8")
    return Instructions(claim=text + documents.contents())


@app.post("/api/dispatches", operation_id="start_dispatch", status_code=202)
def start_dispatch(dispatch: StartDispatch, _: SignedIn) -> None:
    """Ask the agent to work every claim in progress and every waiting one."""
    agent_service.start("dispatches", dispatch.model_dump())


@app.get("/api/dispatches/latest", operation_id="get_latest_dispatch")
def get_latest_dispatch() -> Dispatch | None:
    """Get the dispatch that started last, or nothing if there hasn't been one."""
    with connect() as db:
        return runs.latest_dispatch(db)


@app.post("/api/evaluations", operation_id="start_evaluation", status_code=202)
def start_evaluation(evaluation: StartEvaluation, _: SignedIn) -> None:
    """Ask the agent to work copies of a labelled set's claims."""
    agent_service.start("evaluations", evaluation.model_dump())


@app.get("/api/evaluations", operation_id="list_evaluations")
def list_evaluations() -> list[EvaluationSummary]:
    """List the evaluations, newest first, with their scores."""
    with connect() as db:
        return evaluations.list_evaluations(db)


@app.get("/api/evaluations/{run_id}", operation_id="get_evaluation")
def get_evaluation(run_id: int) -> Evaluation:
    """Get an evaluation, with the agent's decisions beside the handlers'."""
    with connect() as db:
        return evaluations.get_evaluation(db, run_id)


@app.post("/api/runs/dispatches", operation_id="record_dispatch", status_code=201)
def record_dispatch(dispatch: NewDispatch) -> NewRun:
    """Start the record of a dispatch, with the claims it will work."""
    with transaction() as db:
        return NewRun(run_id=runs.record_dispatch(db, dispatch))


@app.post("/api/runs/evaluations", operation_id="record_evaluation", status_code=201)
def record_evaluation(evaluation: NewEvaluation) -> NewRun:
    """Start the record of an evaluation, with its copies of the claims."""
    with transaction() as db:
        return NewRun(run_id=evaluations.record_evaluation(db, evaluation))


@app.get("/api/runs/{run_id}/claims", operation_id="list_run_claims")
def list_run_claims(run_id: int) -> list[RunClaim]:
    """List the claims in a run, in the order to work them."""
    with connect() as db:
        return runs.list_claims(db, run_id)


@app.post("/api/runs/stop", operation_id="stop_runs")
def stop_runs() -> list[str]:
    """Mark a run that is still open as stopped, and list the threads to clear."""
    with transaction() as db:
        return runs.stop(db)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int) -> list[str]:
    """Record that a run has worked all its claims, and list the threads to clear."""
    with transaction() as db:
        return runs.finish(db, run_id)

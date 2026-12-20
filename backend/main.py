"""The UnderCover backend."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI

from backend import (
    agent_service,
    claims,
    configurations,
    documents,
    evaluations,
    judge,
    payout,
    recipes,
    records,
    results,
    round_reports,
    rounds,
    runs,
    settings,
)
from backend.database import connect, is_empty, transaction
from backend.models import (
    Answer,
    Claim,
    ClaimSummary,
    Configuration,
    ConfigurationSummary,
    Customer,
    Dispatch,
    DocumentName,
    Evaluation,
    EvaluationSummary,
    Handler,
    NewDecision,
    NewFailure,
    NewPayment,
    NewPayout,
    NewProposal,
    NewReview,
    NewRoundWork,
    NewRun,
    NewSettings,
    NewStart,
    NewSteps,
    NewWork,
    NextEvaluation,
    Payout,
    Policy,
    Recipe,
    Results,
    Round,
    RoundEnd,
    RoundSummary,
    RunClaim,
    RunConfiguration,
    Section,
    Settings,
    StartDispatch,
    StartEvaluation,
    StartRound,
    Step,
    Verdict,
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
        limit = settings.get(db).payout_approval_limit
        return payout.work_out(policy, covered, limit)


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


@app.get("/api/configurations", operation_id="list_configurations")
def list_configurations() -> list[ConfigurationSummary]:
    """List the versions of the claim agent's configuration, newest first."""
    with connect() as db:
        held_out = evaluations.averages(db, "held_out")
        return configurations.list_configurations(db, held_out)


@app.get("/api/configurations/{version}", operation_id="get_configuration")
def get_configuration(version: int) -> Configuration:
    """Get a version, with what it changed from the one it was made from."""
    with connect() as db:
        held_out = evaluations.averages(db, "held_out")
        return configurations.get_configuration(db, version, held_out)


@app.get("/api/configuration", operation_id="get_current_configuration")
def get_current_configuration() -> RunConfiguration:
    """Get what the claim agent needs of the current version."""
    with connect() as db:
        return configurations.for_the_next_claim(db)


@app.get("/api/settings", operation_id="get_settings")
def get_settings() -> Settings:
    """Get the platform's settings and the models the claim agent may use."""
    with connect() as db:
        return settings.get(db)


@app.put("/api/settings", operation_id="change_settings")
def change_settings(new: NewSettings, handler: Senior) -> Settings:
    """Change the platform's settings, which takes effect from the next decision."""
    with connect() as db:
        settings.change(db, new, handler)
        return settings.get(db)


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
def record_dispatch(dispatch: StartDispatch) -> NewRun:
    """Start the record of a dispatch, with the claims it will work."""
    with transaction() as db:
        return NewRun(run_id=runs.record_dispatch(db, dispatch))


@app.post("/api/runs/evaluations", operation_id="record_evaluation", status_code=201)
def record_evaluation(evaluation: StartEvaluation) -> NewRun:
    """Start the record of an evaluation, with its copies of the claims."""
    with transaction() as db:
        current = configurations.current(db)
        return NewRun(run_id=evaluations.record_evaluation(db, evaluation, current))


@app.get("/api/runs/{run_id}/claims", operation_id="list_run_claims")
def list_run_claims(run_id: int) -> list[RunClaim]:
    """List the claims in a run, in the order to work them."""
    with connect() as db:
        return runs.list_claims(db, run_id)


@app.get("/api/runs/{run_id}/configuration", operation_id="get_run_configuration")
def get_run_configuration(run_id: int) -> RunConfiguration:
    """Get what the claim agent needs of the version that a run uses."""
    with connect() as db:
        return configurations.for_run(db, run_id)


@app.post("/api/runs/stop", operation_id="stop_runs")
def stop_runs() -> list[str]:
    """Stop a run or a round that was left at work, and list the threads to clear."""
    with transaction() as db:
        rounds.stop_working(db)
        return runs.stop(db)


@app.post("/api/runs/{run_id}/finish", operation_id="finish_run")
def finish_run(run_id: int) -> list[str]:
    """Record that a run has worked all its claims, and list the threads to clear."""
    with connect() as db:
        runs.stop_if_cut_short(db, run_id)
        explained = evaluations.explanations(db, run_id, "running")
    # The judge takes a while, so nothing holds on to the database meanwhile.
    grades = judge.grade(explained)
    with transaction() as db:
        evaluations.save_grades(db, grades)
        return runs.finish(db, run_id)


@app.get("/api/recipes", operation_id="list_recipes")
def list_recipes() -> list[Recipe]:
    """List the versions of the improver's recipe, newest first."""
    with connect() as db:
        return recipes.list_recipes(db)


@app.get("/api/rounds", operation_id="list_rounds")
def list_rounds() -> list[RoundSummary]:
    """List the improver's rounds, newest first."""
    with connect() as db:
        return round_reports.list_rounds(db)


@app.get("/api/rounds/{round_id}", operation_id="get_round")
def get_round(round_id: int) -> Round:
    """Get a round, with how far it has got and what waits for a handler."""
    with connect() as db:
        return round_reports.get_round(db, round_id)


@app.post("/api/rounds", operation_id="start_round", status_code=202)
def start_round(handler: Senior) -> None:
    """Ask the improver to start a round, unless one is open."""
    with connect() as db:
        rounds.check_none_open(db)
    agent_service.start("rounds", {"handler_id": handler.handler_id})


@app.post("/api/rounds/{round_id}/stop", operation_id="stop_round")
def stop_round(round_id: int, handler: Senior) -> None:
    """Stop a round, so that the improver and its evaluations go no further."""
    with transaction() as db:
        rounds.stop(db, round_id, handler)


@app.post(
    "/api/rounds/{round_id}/approval", operation_id="decide_proposal", status_code=202
)
def decide_proposal(round_id: int, answer: Answer, handler: Senior) -> None:
    """Approve or reject what the improver proposes, and let it carry on."""
    review = {**answer.model_dump(), "handler_id": handler.handler_id}
    agent_service.start(f"rounds/{round_id}/approval", review)


@app.post("/api/rounds/record", operation_id="record_round", status_code=201)
def record_round(new: StartRound) -> Round:
    """Start the record of a round, with the settings as they are now."""
    with transaction() as db:
        return round_reports.get_round(db, rounds.record(db, new.handler_id))


@app.post("/api/rounds/{round_id}/evaluations", operation_id="record_round_evaluation")
def record_round_evaluation(round_id: int) -> NextEvaluation:
    """Start the next evaluation that a round needs, if there is one it can afford."""
    with transaction() as db:
        return NextEvaluation(run_id=rounds.next_evaluation(db, round_id))


@app.get("/api/rounds/{round_id}/results", operation_id="get_results")
def get_results(round_id: int) -> Results:
    """Get what the improver reads before it proposes a change."""
    with connect() as db:
        return results.get_results(db, round_id)


@app.post(
    "/api/rounds/{round_id}/work", operation_id="record_round_work", status_code=201
)
def record_round_work(round_id: int, work: NewRoundWork) -> None:
    """Record the tokens and the cost of one of the improver's model calls."""
    with connect() as db:
        rounds.record_work(db, round_id, work)


@app.post(
    "/api/rounds/{round_id}/proposal", operation_id="record_proposal", status_code=201
)
def record_proposal(round_id: int, proposal: NewProposal) -> None:
    """Record a proposal of the improver's, which then waits for a handler."""
    with transaction() as db:
        rounds.propose(db, round_id, proposal)


@app.post("/api/rounds/{round_id}/review", operation_id="record_review")
def record_review(round_id: int, review: NewReview) -> None:
    """Record a handler's answer to a proposal, and save what they approved."""
    with transaction() as db:
        rounds.review(db, round_id, review)


@app.post("/api/rounds/{round_id}/verdict", operation_id="record_verdict")
def record_verdict(round_id: int) -> Verdict:
    """Keep the version that a round tried, or roll it back, by our rule."""
    with transaction() as db:
        return rounds.record_verdict(db, round_id)


@app.post("/api/rounds/{round_id}/finish", operation_id="finish_round")
def finish_round(round_id: int, ending: RoundEnd) -> None:
    """Close a round that the improver is done with, or that a problem stopped."""
    with transaction() as db:
        rounds.finish(db, round_id, ending.problem)

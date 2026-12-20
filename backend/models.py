"""What the API takes and returns."""

from typing import Annotated, Literal, Self

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    model_validator,
)

Amount = Annotated[
    float,
    Field(ge=0, allow_inf_nan=False),
    AfterValidator(lambda amount: round(amount, 2)),
]
Text = Annotated[str, Field(min_length=1)]
# What a run spent on a claim that it hasn't started is nothing.
Spent = Annotated[float, BeforeValidator(lambda total: total or 0)]
Status = Literal[
    "waiting", "in_progress", "awaiting_sign_off", "decided", "needs_handler"
]
Decision = Literal["approve", "decline", "refer"]
DocumentName = Literal["policy_wording", "claims_manual"]
RunStatus = Literal["running", "finished", "stopped"]
ClaimSet = Literal["evaluation", "held_out"]
Agents = Annotated[int, Field(ge=1, le=25)]
Share = Annotated[float, Field(ge=0, le=1)]
# From 0 for an F to 3 for an A.
Grade = Annotated[float, Field(ge=0, le=3)]
Letter = Literal["F", "C", "B", "A"]
VersionStatus = Literal["current", "replaced", "rolled_back", "in_test"]
Stage = Literal[
    "first_evaluations",
    "improving",
    "change_waiting",
    "evaluations",
    "verdict",
    "recipe_waiting",
    "finished",
    "stopped",
]
ProposalKind = Literal["change", "recipe"]
Benefit = Literal[
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]
LineKind = Literal[
    "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
]


class ClaimSummary(BaseModel):
    """A claim's row in the queue."""

    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    submitted_on: str
    amount_claimed: float
    status: Status
    failures: int
    decision: Decision | None
    payout: float | None


class Item(BaseModel):
    """One thing the customer is claiming for."""

    description: str
    category: str
    amount: float


class Document(BaseModel):
    """A supporting document, as text."""

    name: str
    type: str
    content: str


class Outcome(BaseModel):
    """The agent's decision on a claim."""

    reason: str
    policy_section: str
    decision: Decision
    payout: float
    decided_at: str


class SignOff(BaseModel):
    """A handler's sign-off on a payout over the limit."""

    handler_name: str
    signed_off_at: str


class Payment(BaseModel):
    """The payment recorded for a claim."""

    amount: float
    paid_at: str


class CopyOf(BaseModel):
    """The claim that an evaluation's copy was made from."""

    claim_id: str
    evaluation_id: int


class Claim(BaseModel):
    """A claim in full, with where it stands."""

    claim_id: str
    claim_type: str
    submitted_on: str
    incident_date: str
    incident_location: str
    summary: str
    story: str
    items: list[Item]
    amount_claimed: float
    documents: list[Document]
    status: Status
    thread_id: str | None
    failures: int
    outcome: Outcome | None
    sign_off: SignOff | None
    payment: Payment | None
    copy_of: CopyOf | None


class Plan(BaseModel):
    """A plan's limits."""

    name: str
    trip_cancellation_max: float
    trip_delay_waiting_hours: int
    trip_delay_max: float
    baggage_delay_waiting_hours: int
    baggage_delay_max: float
    baggage_max: float
    per_item_limit: float
    passport_max: float
    emergency_medical_max: float
    deductible: float


class AddOn(BaseModel):
    """An add-on the customer bought."""

    name: str
    effect: str
    electronics_per_item_limit: float | None = None


class Trip(BaseModel):
    """The covered trip."""

    destination: str
    departs_on: str
    returns_on: str
    trip_cost: float


class Policy(BaseModel):
    """A policy, with its plan's limits and its add-ons."""

    policy_id: str
    plan: Plan
    add_ons: list[AddOn]
    purchased_on: str
    trip: Trip
    travelers: list[str]
    status: str


class PreviousClaim(BaseModel):
    """A claim the customer made before this one."""

    claim_id: str
    filed_on: str
    incident_date: str
    claim_type: str
    summary: str
    outcome: str
    amount_paid: float


class Customer(BaseModel):
    """A customer's name and claim history, without their contact details."""

    name: str
    customer_since: str
    previous_claims: list[PreviousClaim]


class Handler(BaseModel):
    """A claims handler."""

    handler_id: str
    name: str
    role: str
    can_approve_over_limit: bool


class Section(BaseModel):
    """A section of the policy wording or the claims manual, in Markdown."""

    title: str
    text: str


class Scores(BaseModel):
    """How an evaluation's decisions compare with the handlers' own."""

    decision_accuracy: float
    accuracy: float
    grade: float | None
    cost_of_mistakes: float
    straight_through_rate: float
    model_cost_per_claim: float
    seconds_per_claim: float


class RunConfiguration(BaseModel):
    """What the claim agent is built from."""

    version: int
    instructions: str
    model: str
    reasoning_effort: str


class ConfigurationSummary(BaseModel):
    """A version of the claim agent's configuration, with how it came about."""

    version: int
    status: VersionStatus
    model: str
    reasoning_effort: str
    based_on: int | None
    reason: str
    proposed_by: str
    approved_by: str | None
    created_at: str
    held_out: Scores | None


class DiffPart(BaseModel):
    """Some words of a line, and whether they changed."""

    text: str
    changed: bool


class DiffLine(BaseModel):
    """A line of a comparison. A gap stands for the unchanged lines left out."""

    kind: Literal["same", "added", "removed", "gap"]
    parts: list[DiffPart]


class Configuration(ConfigurationSummary):
    """A version in full, with what it changed from the one it was made from."""

    instructions: str
    contents: str
    before: ConfigurationSummary | None
    changes: list[DiffLine]


class Recipe(BaseModel):
    """A version of the improver's recipe, with what it changed from the last one."""

    version: int
    current: bool
    recipe: str
    reason: str
    proposed_by: str
    approved_by: str | None
    created_at: str
    changes: list[DiffLine]


class AllowedModel(BaseModel):
    """A model the claim agent may use, with its price for a million tokens."""

    model: str
    reasoning_efforts: list[str]
    input_price: float
    output_price: float


class Objectives(BaseModel):
    """The least that a version may score on the held-out set."""

    accuracy: Share
    grade: Grade


class Margins(BaseModel):
    """How far each measure may move. Cost and time are shares of the old value."""

    accuracy: Share
    grade: Grade
    cost_per_claim: Annotated[float, Field(ge=0, le=10)]
    seconds_per_claim: Annotated[float, Field(ge=0, le=10)]


class NewSettings(BaseModel):
    """The settings that a senior handler can change."""

    payout_approval_limit: Amount
    objectives: Objectives
    noise: Margins
    tolerance: Margins
    round_spending_limit: Amount
    agents: Agents


class RoundSettings(NewSettings):
    """The settings that a round works to, with the models allowed."""

    models: list[AllowedModel]


class Settings(RoundSettings):
    """The settings as they are now, with the models allowed."""

    changed_at: str
    changed_by: str | None
    model_name: str | None


class RunClaim(BaseModel):
    """A claim in a run: where it stands now, and what the run spent on it."""

    claim_id: str
    summary: str
    status: Status
    decision: Decision | None
    payout: float | None
    started_at: str | None
    seconds: Spent
    cost: Spent


class HeldPayout(BaseModel):
    """A payout that is waiting for a sign-off."""

    claim_id: str
    payout: float


class Summary(BaseModel):
    """How a run's claims stand now that it is over."""

    approved: int
    declined: int
    referred: int
    awaiting_sign_off: list[HeldPayout]
    needs_handler: list[str]
    in_progress: list[str]


class Dispatch(BaseModel):
    """A dispatch, with its claims, its model cost and how long it took."""

    run_id: int
    status: RunStatus
    agents: int
    version: int
    model: str
    reasoning_effort: str
    started_at: str
    finished_at: str | None
    seconds: float | None
    cost: float
    claims: list[RunClaim]
    summary: Summary | None


class ClaimGrade(BaseModel):
    """How well the agent explained a decision, next to the handler's own reason.

    The two checks say how likely it is that the agent gave the same grounds and the
    same section.
    """

    letter: Letter
    score: Grade
    same_grounds: Share
    same_section: Share
    cost: float


class EvaluatedClaim(BaseModel):
    """A claim in an evaluation, with the agent's decision beside the handler's."""

    claim_id: str
    copy_of: str
    summary: str
    status: Status
    decision: Decision | None
    payout: float | None
    reason: str | None
    handler_decision: Decision
    handler_payout: float
    correct: bool | None
    cost_of_mistake: float | None
    grade: ClaimGrade | None
    started_at: str | None
    seconds: Spent
    cost: Spent


class EvaluationSummary(BaseModel):
    """An evaluation, with its settings and its scores once it has finished."""

    run_id: int
    status: RunStatus
    claim_set: ClaimSet
    tiny: bool
    agents: int
    round_id: int | None
    version: int
    model: str
    reasoning_effort: str
    started_at: str
    finished_at: str | None
    seconds: float | None
    claims_worked: int
    claims_in_total: int
    judge_cost: float
    scores: Scores | None


class Evaluation(EvaluationSummary):
    """An evaluation with its claims."""

    claims: list[EvaluatedClaim]


class NewRun(BaseModel):
    """The run whose record has been started."""

    run_id: int


class StartDispatch(BaseModel):
    """How many claim agents work at once."""

    agents: Agents


class StartEvaluation(StartDispatch):
    """The labelled set to work, whole or just its tiny claims."""

    claim_set: ClaimSet
    tiny: bool


class NewStart(BaseModel):
    """The conversation that is starting on a claim."""

    thread_id: Text


class NewStep(BaseModel):
    """Something the agent did, with a short title and the details."""

    title: Text
    detail: str


class NewSteps(BaseModel):
    """What the agent just did, in order."""

    steps: list[NewStep]


class Step(NewStep):
    """A step in the agent's work on a claim."""

    step_id: int
    created_at: str


class NewWork(BaseModel):
    """A stretch of the agent's work, with what its model call used if it made one."""

    run_id: int | None
    seconds: Annotated[float, Field(ge=0)]
    input_tokens: Annotated[int, Field(ge=0)]
    output_tokens: Annotated[int, Field(ge=0)]
    cost: Annotated[float, Field(ge=0)]


class NewFailure(BaseModel):
    """What stopped the agent from deciding a claim."""

    reason: Text


class NewDecision(BaseModel):
    """A decision on a claim. The payout is zero unless the claim is approved."""

    reason: Text
    policy_section: Text
    decision: Decision
    payout: Amount

    @model_validator(mode="after")
    def payout_matches_decision(self) -> Self:
        """Check that an approval pays something and any other decision pays nothing."""
        if (self.decision == "approve") != (self.payout > 0):
            raise ValueError("An approval needs a payout above 0. Others need 0.")
        return self


class PayoutLine(BaseModel):
    """One covered item or expense, with the total claimed for it before any limits."""

    description: Text
    kind: LineKind
    amount: Amount
    quantity: Annotated[int, Field(ge=1)]
    nights: Annotated[int, Field(ge=0)]
    hours: Annotated[float, Field(ge=0, allow_inf_nan=False)]


class NewPayout(BaseModel):
    """What an approved claim covers, and what others have paid for the same loss."""

    benefit: Benefit
    lines: Annotated[list[PayoutLine], Field(min_length=1)]
    paid_by_others: Amount


class PayoutStep(BaseModel):
    """One line of the calculation."""

    step: str
    amount: float


class Payout(BaseModel):
    """A payout, with the calculation behind it and whether it needs a sign-off."""

    calculation: list[PayoutStep]
    payout: float
    needs_sign_off: bool


class NewPayment(BaseModel):
    """The amount to pay."""

    amount: Amount


class StartRound(BaseModel):
    """The handler who starts a round."""

    handler_id: str


class NewProposal(BaseModel):
    """What the improver proposes: new instructions with a model, or a new recipe."""

    kind: ProposalKind
    text: Text
    model: str | None
    reasoning_effort: str | None
    reason: str


class Proposal(NewProposal):
    """A proposal that waits for a handler, with what it would change."""

    number: int
    model_before: str | None
    reasoning_effort_before: str | None
    changes: list[DiffLine]


class Answer(BaseModel):
    """A handler's answer to the proposal they were shown."""

    number: int
    decision: Literal["approve", "reject"]
    reason: str

    @model_validator(mode="after")
    def rejection_has_a_reason(self) -> Self:
        """Check that the improver will hear why its proposal was rejected."""
        if self.decision == "reject" and not self.reason.strip():
            raise ValueError("A rejection needs a reason.")
        return self


class NewReview(Answer):
    """A handler's answer, as the agent's service records it."""

    handler_id: str


class Review(BaseModel):
    """What a handler decided on a proposal, and when."""

    kind: ProposalKind
    proposed_reason: str
    decision: Literal["approve", "reject"]
    reason: str
    handler_name: str
    reviewed_at: str


class NextEvaluation(BaseModel):
    """The next evaluation to work for a round, or none."""

    run_id: int | None


class NewRoundWork(BaseModel):
    """What one of the improver's model calls used."""

    input_tokens: Annotated[int, Field(ge=0)]
    output_tokens: Annotated[int, Field(ge=0)]
    cost: Annotated[float, Field(ge=0)]


class Verdict(BaseModel):
    """What our rule made of a new version, with the scores behind it."""

    version: int
    kept: bool
    why: str
    current_version: int
    held_out_before: Scores | None
    held_out_after: Scores | None
    evaluation_after: Scores | None


class RoundEnd(BaseModel):
    """How a round ended, with the problem if something went wrong."""

    problem: str | None


class RoundSummary(BaseModel):
    """A round, with the version it tried, the scores and the verdict."""

    round_id: int
    stage: Stage
    recipe_version: int
    based_on: int
    version: int | None
    model: str | None
    reasoning_effort: str | None
    reason: str | None
    held_out_before: Scores | None
    held_out_after: Scores | None
    kept: bool | None
    why: str | None
    cost: float
    spending_limit: float
    started_by: str
    started_at: str
    stopped_by: str | None
    ended_at: str | None
    problem: str | None
    reviews: list[Review]


class Progress(BaseModel):
    """How far a round has got with its evaluations."""

    run_id: int
    number: int
    claims_worked: int
    claims_in_total: int


class Round(RoundSummary):
    """A round in full, with what waits for a handler."""

    thread_id: str
    recipe: str
    settings: RoundSettings
    evaluation: Progress | None
    proposal: Proposal | None


class AgentAnswer(BaseModel):
    """The agent's decision on a claim, as the improver sees it."""

    decision: Decision | None
    payout: float | None
    reason: str | None
    section: str | None


class HandlerAnswer(BaseModel):
    """The handler's decision on a claim in the evaluation set."""

    decision: Decision
    payout: float
    reason: str
    reference: str


class Comparison(BaseModel):
    """A claim in the evaluation set, with both answers and the judge's grade."""

    claim_id: str
    summary: str
    agent: AgentAnswer
    handler: HandlerAnswer
    judge: ClaimGrade | None


class EarlierRound(BaseModel):
    """What an earlier round tried, and how it went."""

    round_id: int
    recipe_version: int
    version: int | None
    model: str | None
    reasoning_effort: str | None
    reason: str | None
    held_out_before: Scores | None
    held_out_after: Scores | None
    kept: bool | None
    why: str | None
    rejected_because: list[str]


class Results(BaseModel):
    """Everything the improver reads. Of the held-out set it sees the scores alone."""

    current_version: RunConfiguration
    contents_added_to_the_instructions: str
    scores: dict[ClaimSet, Scores]
    wrong: list[Comparison]
    explained_least_well: list[Comparison]
    earlier_rounds: list[EarlierRound]
    objectives_on_the_held_out_set: Objectives
    noise: Margins
    tolerance: Margins
    rule: str
    spending_limit_left: float
    models_allowed: list[AllowedModel]

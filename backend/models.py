"""What the API takes and returns."""

from typing import Literal

from pydantic import BaseModel

Status = Literal["waiting", "in_progress", "awaiting_sign_off", "decided"]
Decision = Literal["approve", "decline", "refer"]


class ClaimSummary(BaseModel):
    """A claim's row in the queue."""

    claim_id: str
    customer_name: str
    claim_type: str
    summary: str
    submitted_on: str
    amount_claimed: float
    status: Status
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
    outcome: Outcome | None
    sign_off: SignOff | None
    payment: Payment | None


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

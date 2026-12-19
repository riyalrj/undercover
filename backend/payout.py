"""UnderCover's payout rules for an approved claim.

The rules come from section 10 of the policy wording and sections 6, 7 and 10 of
the claims manual. The plan's limits and the add-ons come with the policy.
"""

from math import ceil, inf

from backend.models import Benefit, NewPayout, Payout, PayoutLine, PayoutStep, Policy

CASH_LIMIT = 100.0
HOTEL_NIGHT_LIMIT = 350.0
MEALS_PER_TRAVELER_PER_DAY = 35.0
DEDUCTIBLE_BENEFITS = {"baggage", "emergency_medical"}


def step(description: str, amount: float) -> PayoutStep:
    """Make one line of the calculation, rounded to the cent."""
    return PayoutStep(step=description, amount=round(amount, 2))


def electronics_limit(policy: Policy) -> float:
    """Return the limit for one electronic item, which an add-on can raise."""
    raised = [add_on.electronics_per_item_limit or 0 for add_on in policy.add_ons]
    return max([policy.plan.per_item_limit, *raised])


def limit_for(line: PayoutLine, policy: Policy) -> float:
    """Return the most we pay for a line, or infinity if it has no limit of its own."""
    travelers = len(policy.travelers)
    match line.kind:
        case "item":
            return policy.plan.per_item_limit * line.quantity
        case "electronics":
            return electronics_limit(policy) * line.quantity
        case "hotel":
            return HOTEL_NIGHT_LIMIT * ceil(travelers / 2) * line.nights
        case "meals_without_receipts":
            return MEALS_PER_TRAVELER_PER_DAY * travelers * ceil(line.hours / 24)
        case _:
            return inf


def eligible_amount(line: PayoutLine, policy: Policy) -> PayoutStep:
    """Return the amount claimed for a line, or its limit if that is lower."""
    limit = limit_for(line, policy)
    if line.amount > limit:
        return step(f"{line.description}, limited to ${limit:,.2f}", limit)
    return step(line.description, line.amount)


def maximum_for(benefit: Benefit, policy: Policy) -> float:
    """Return the most the plan pays for a benefit."""
    plan = policy.plan
    maximums: dict[Benefit, float] = {
        "trip_cancellation": min(plan.trip_cancellation_max, policy.trip.trip_cost),
        "trip_interruption": min(plan.trip_cancellation_max, policy.trip.trip_cost),
        "trip_delay": plan.trip_delay_max,
        "baggage_delay": plan.baggage_delay_max,
        "baggage": plan.baggage_max,
        "passport": plan.passport_max,
        "emergency_medical": plan.emergency_medical_max,
    }
    return maximums[benefit]


def work_out(policy: Policy, new: NewPayout, approval_limit: float) -> Payout:
    """Work out a payout step by step, in the order the policy wording gives."""
    lines = [line for line in new.lines if line.kind != "cash"]
    calculation = [eligible_amount(line, policy) for line in lines]
    if cash := sum(line.amount for line in new.lines if line.kind == "cash"):
        title = f"Cash, up to ${CASH_LIMIT:,.0f} in all"
        calculation.append(step(title, min(cash, CASH_LIMIT)))
    total = sum(entry.amount for entry in calculation)

    if new.paid_by_others:
        title = "Less what others have paid or refunded"
        calculation.append(step(title, -new.paid_by_others))
        total -= new.paid_by_others

    if new.benefit in DEDUCTIBLE_BENEFITS and policy.plan.deductible and total > 0:
        deductible = min(policy.plan.deductible, total)
        calculation.append(step("Less the deductible", -deductible))
        total -= deductible

    maximum = maximum_for(new.benefit, policy)
    if total > maximum:
        title = f"Less the amount over the maximum of ${maximum:,.0f}"
        calculation.append(step(title, maximum - total))
        total = maximum

    if total < 0:
        calculation.append(step("Nothing is left to pay", -total))
        total = 0.0

    payout = round(total, 2)
    return Payout(
        calculation=calculation, payout=payout, needs_sign_off=payout > approval_limit
    )

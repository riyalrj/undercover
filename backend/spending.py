"""What a round has spent, and what its next evaluations are likely to cost."""

from collections import defaultdict
from collections.abc import Sequence
from statistics import fmean
from typing import Any

from sqlalchemy import ColumnElement, Connection, Select, func, select

from backend.database import claims, grades, round_work, rounds, runs
from backend.database import work as claim_work
from backend.models import AllowedModel
from backend.runs import SPENT


def total(costs: Select[Any]) -> ColumnElement[float]:
    """Add up one kind of cost for a round, inside a query over the rounds."""
    return func.coalesce(costs.correlate(rounds).scalar_subquery(), 0)


OF_THIS_ROUND = runs.c.round_id == rounds.c.round_id
COST = (
    total(
        select(func.sum(claim_work.c.cost))
        .join(runs, runs.c.run_id == claim_work.c.run_id)
        .where(OF_THIS_ROUND)
    )
    + total(
        select(func.sum(grades.c.cost))
        .join(claims, claims.c.claim_id == grades.c.claim_id)
        .join(runs, runs.c.run_id == claims.c.evaluation_id)
        .where(OF_THIS_ROUND)
    )
    + total(
        select(func.sum(round_work.c.cost)).where(
            round_work.c.round_id == rounds.c.round_id
        )
    )
).label("cost")


def highest_cost_per_claim(db: Connection) -> dict[str, float]:
    """Return the most that a run's claims have cost on average, for each model."""
    query = select(runs.c.model, runs.c.run_id, SPENT.c.cost)
    costs: defaultdict[tuple[str, int], list[float]] = defaultdict(list)
    for model, run_id, cost in db.execute(
        query.join(SPENT, SPENT.c.run_id == runs.c.run_id)
    ):
        costs[model, run_id].append(cost)
    highest: defaultdict[str, float] = defaultdict(float)
    for (model, _), each in costs.items():
        highest[model] = max(highest[model], fmean(each))
    return dict(highest)


def cost_per_claim(
    db: Connection, models: Sequence[AllowedModel], model: str, current: str
) -> float:
    """Estimate what a claim costs with a model.

    A model that hasn't run yet is priced from the current one, by whichever of its
    two prices has gone up more.
    """
    seen = highest_cost_per_claim(db)
    if model in seen:
        return seen[model]
    prices = {each.model: each for each in models}
    cost = seen.get(current, 0)
    if not cost or current not in prices:
        return cost
    new, old = prices[model], prices[current]
    return cost * max(
        new.input_price / old.input_price, new.output_price / old.output_price
    )

"""Our rule for a new version, with every measure worked out by hand."""

import json
from fractions import Fraction

import pytest

from backend.database import ROOT
from backend.models import NewSettings, Scores
from backend.rule import compare, keep_or_roll_back

OLD = {
    "accuracy": 0.72,
    "grade": 2.0,
    "model_cost_per_claim": 0.002,
    "seconds_per_claim": 20.0,
}
NOT_IN_THE_RULE = {
    "decision_accuracy": 0.8,
    "cost_of_mistakes": 900.0,
    "straight_through_rate": 0.9,
}


def scores(**changes):
    return Scores(**NOT_IN_THE_RULE, **{**OLD, **changes})


@pytest.fixture
def agreed():
    """The settings as they start, with the lab's numbers."""
    text = (ROOT / "data" / "improvement.json").read_text("utf-8")
    return NewSettings(payout_approval_limit=1000, **json.loads(text))


def judge(agreed, old=None, **new):
    return keep_or_roll_back(scores(**new), scores(**(old or {})), agreed)


def test_a_version_that_is_kept(agreed):
    # Accuracy is up 0.12, over its noise of 0.1. The cost is up 90%, within 100%, and
    # the time 20%, within 25%. The grade is down 0.1, within 0.15.
    new = {"accuracy": 0.84, "grade": 1.9}
    spent = {"model_cost_per_claim": 0.0038, "seconds_per_claim": 24.0}
    kept = (True, "Accuracy improved by more than the noise.")
    assert judge(agreed, **new, **spent) == kept


def test_a_version_that_is_rolled_back(agreed):
    # Accuracy is up 0.12, but the time is up 30%, over its tolerance of 25%.
    why = "Time per claim got worse by more than the tolerance."
    assert judge(agreed, accuracy=0.84, seconds_per_claim=26.0) == (False, why)


@pytest.mark.parametrize(
    ("new", "why"),
    [
        ({"accuracy": 0.58}, "Accuracy missed the objective."),
        (
            {"accuracy": 0.5, "grade": 0.9, "seconds_per_claim": 60.0},
            "Accuracy and grade missed the objective.",
        ),
        ({"grade": 1.84}, "Grade got worse by more than the tolerance."),
        (
            {"model_cost_per_claim": 0.0041, "seconds_per_claim": 25.1},
            "Cost per claim and time per claim got worse by more than the tolerance.",
        ),
        ({}, "Nothing improved by more than the noise."),
        (
            {"accuracy": 0.82, "grade": 2.15, "seconds_per_claim": 17.0},
            "Nothing improved by more than the noise.",
        ),
        (
            {"accuracy": 1.0, "grade": None},
            "It has no grade, as the judge graded none of its claims.",
        ),
    ],
)
def test_each_reason_to_roll_back(agreed, new, why):
    assert judge(agreed, **new) == (False, why)


@pytest.mark.parametrize(
    ("new", "why"),
    [
        ({"grade": 2.16}, "Grade improved by more than the noise."),
        (
            {"model_cost_per_claim": 0.0016, "seconds_per_claim": 16.0},
            "Cost per claim and time per claim improved by more than the noise.",
        ),
    ],
)
def test_each_measure_can_carry_a_version(agreed, new, why):
    assert judge(agreed, **new) == (True, why)


def test_cost_and_time_are_shares_of_the_old_value(agreed):
    # Both cost $0.001 more. That is half as much again from $0.002, and three times as
    # much from $0.0005.
    half_more = judge(agreed, accuracy=0.84, model_cost_per_claim=0.003)
    cheap = {"model_cost_per_claim": 0.0005}
    three_times = judge(agreed, cheap, accuracy=0.84, model_cost_per_claim=0.0015)
    assert (half_more[0], three_times[0]) == (True, False)


def test_a_cost_of_nothing(agreed):
    """A free model has no share to save, and any cost is worse than none."""
    free = {"model_cost_per_claim": 0.0}
    assert compare(scores(**free), scores(**free), agreed) == ([], [])
    assert compare(scores(), scores(**free), agreed) == ([], ["cost_per_claim"])


def test_an_old_version_without_a_grade(agreed):
    """There is nothing to compare the new grade with, so the other measures decide."""
    assert judge(agreed, {"grade": None}, accuracy=0.84)[0]
    assert not judge(agreed, {"grade": None}, grade=3.0)[0]


def test_accuracies_exactly_at_the_noise_and_the_tolerance(agreed):
    """Two versions 5 claims in 50 apart are at the limit, and never over it."""
    tenth = Fraction(1, 10)
    pairs = [(new, old) for new in range(51) for old in range(51)]
    assert sum(abs(new - old) == 5 for new, old in pairs) == 92
    for new, old in pairs:
        moved = Fraction(new - old, 50)
        better, worse = compare(
            scores(accuracy=new / 50), scores(accuracy=old / 50), agreed
        )
        assert ("accuracy" in better, "accuracy" in worse) == (
            moved > tenth,
            -moved > tenth,
        )


def test_an_accuracy_exactly_at_the_objective(agreed):
    """Two runs of 0.64 and 0.56 average to just under 0.6 on a computer."""
    average = (0.64 + 0.56) / 2
    assert judge(agreed, {"accuracy": 0.48}, accuracy=average)[0]

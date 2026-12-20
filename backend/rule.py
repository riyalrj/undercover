"""Our rule for a new version of the claim agent: keep it, or roll it back.

Accuracy and the grade are compared as differences, and cost and time as shares of the
old value. Differences are rounded, as 0.34 - 0.24 isn't quite 0.1 to a computer.
"""

from math import inf

from backend.models import NewSettings, Objectives, Scores

NAMES = {
    "accuracy": "accuracy",
    "grade": "grade",
    "cost_per_claim": "cost per claim",
    "seconds_per_claim": "time per claim",
}


def difference(new: float, old: float) -> float:
    """Return how far a measure has moved."""
    return round(new - old, 9)


def saving(new: float, old: float) -> float:
    """Return the share of the old value that the new one saves."""
    if not old:
        return -inf if new else 0
    return round((old - new) / old, 9)


def gains(new: Scores, old: Scores) -> dict[str, float]:
    """Return how much each measure got better, or worse when it is below zero."""
    gained = {
        "accuracy": difference(new.accuracy, old.accuracy),
        "cost_per_claim": saving(new.model_cost_per_claim, old.model_cost_per_claim),
        "seconds_per_claim": saving(new.seconds_per_claim, old.seconds_per_claim),
    }
    if new.grade is not None and old.grade is not None:
        gained["grade"] = difference(new.grade, old.grade)
    return gained


def compare(
    new: Scores, old: Scores, settings: NewSettings
) -> tuple[list[str], list[str]]:
    """Return what improved by more than its noise, and what got worse than allowed."""
    noise, tolerance = settings.noise.model_dump(), settings.tolerance.model_dump()
    gained = gains(new, old)
    better = [name for name in NAMES if gained.get(name, 0) > noise[name]]
    worse = [name for name in NAMES if -gained.get(name, 0) > tolerance[name]]
    return better, worse


def missed(new: Scores, objectives: Objectives) -> list[str]:
    """Return the objectives that a version falls short of."""
    return [
        name
        for name, floor in objectives.model_dump().items()
        if difference(getattr(new, name), floor) < 0
    ]


def listed(names: list[str]) -> str:
    """Write measures as words, such as "Accuracy and time per claim"."""
    *most, last = [NAMES[name] for name in names]
    words = f"{', '.join(most)} and {last}" if most else last
    return words[0].upper() + words[1:]


def keep_or_roll_back(
    new: Scores, old: Scores, settings: NewSettings
) -> tuple[bool, str]:
    """Decide whether to keep a version, from its held-out scores and the old ones."""
    if new.grade is None:
        return False, "It has no grade, as the judge graded none of its claims."
    if short := missed(new, settings.objectives):
        return False, f"{listed(short)} missed the objective."
    better, worse = compare(new, old, settings)
    if worse:
        return False, f"{listed(worse)} got worse by more than the tolerance."
    if not better:
        return False, "Nothing improved by more than the noise."
    return True, f"{listed(better)} improved by more than the noise."

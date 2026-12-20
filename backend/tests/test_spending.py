"""What a round costs, what it can afford, and what happens at its limit."""

import pytest

from backend import spending
from backend.database import connect
from backend.settings import models_allowed
from backend.tests.playing import CHANGE

LUNA = "openai/gpt-6-luna"
GEMINI = {"model": "google/gemini-3.5-flash-lite", "reasoning_effort": "low"}
# What the stand-in for the judge charges for each claim.
GRADE = 0.00003


@pytest.fixture
def limit(client):
    """Change the spending limit for the rounds that start after this."""

    def change(amount):
        settings = client.get("/api/settings").json()
        new = {**settings, "round_spending_limit": amount}
        assert client.put("/api/settings", json=new).status_code == 200

    return change


def test_a_rounds_cost_by_hand(client, player, few, evaluation):
    few(3, 2)
    round_id = player.ready(cost=0.002)
    for cost in (0.004, 0.01):
        work = {"input_tokens": 100, "output_tokens": 20, "cost": cost}
        client.post(f"/api/rounds/{round_id}/work", json=work)
    # An evaluation started on the Scoreboard isn't the round's.
    player.evaluate(evaluation(), cost=1)
    claims = 3 + 2 + 2
    expected = claims * 0.002 + claims * GRADE + 0.004 + 0.01
    assert player.get(round_id)["cost"] == pytest.approx(expected)
    [summary] = client.get("/api/rounds").json()
    assert (summary["cost"], summary["spending_limit"]) == (
        pytest.approx(expected),
        0.5,
    )


def test_the_estimate_for_a_claim(player, few):
    few(2, 2)
    with connect() as db:
        assert spending.cost_per_claim(db, models_allowed(), LUNA, LUNA) == 0
    round_id = player.start()["round_id"]
    for cost in (0.002, 0.003, 0.001):
        player.evaluate(player.next_evaluation(round_id), cost=cost)
    with connect() as db:
        # The dearest run counts, at $0.003 for each claim.
        seen = spending.cost_per_claim(db, models_allowed(), LUNA, LUNA)
        assert seen == pytest.approx(0.003)
        # Gemini's input costs 3 times as much as Luna's, and its output 5 times:
        # $0.30 to $0.10 and $2.50 to $0.50 for a million tokens.
        new = spending.cost_per_claim(db, models_allowed(), GEMINI["model"], LUNA)
        assert new == pytest.approx(0.015)
        # With no prices for the model in use, there is nothing to scale by.
        [_, gemini, _] = models_allowed()
        same = spending.cost_per_claim(db, [gemini], gemini.model, LUNA)
        assert same == pytest.approx(0.003)


def test_a_version_that_the_round_cant_afford(player, few, limit):
    """Its three evaluations are counted together, before the first one starts."""
    few(3, 2)
    limit(0.1)
    round_id = player.ready(cost=0.002)
    # That spent $0.014 on 7 claims, and the judge. Another 7 at 5 times the price
    # come to $0.07, and $0.0858 is left.
    player.change(round_id, {**CHANGE, **GEMINI})
    assert player.next_evaluation(round_id)

    # A round with a limit of $0.06 can't pay for those $0.07.
    player.client.post(f"/api/rounds/{round_id}/stop")
    limit(0.06)
    round_id = player.start()["round_id"]
    assert player.get(round_id)["stage"] == "improving"
    player.change(round_id, {**CHANGE, **GEMINI})
    assert player.next_evaluation(round_id) is None
    verdict = player.verdict(round_id)
    assert verdict["why"] == "Its evaluations would go over the round's spending limit."
    assert (verdict["kept"], verdict["held_out_after"]) == (False, None)
    assert verdict["held_out_before"]["accuracy"] == 1
    assert player.versions() == ["current", "rolled_back", "rolled_back"]


def test_an_evaluation_cut_short_by_the_limit(client, player, few, limit, stub_judge):
    few(4, 2)
    limit(0.1)
    round_id = player.ready(cost=0.001)
    player.change(round_id)
    asked = len(stub_judge.asked)
    run_id = player.next_evaluation(round_id)
    # $0.00824 is spent. Two claims at $0.05 go over the limit, so two never start.
    refusals = player.evaluate(run_id, cost=0.05)
    full = "Its round has spent its limit, so no more of its claims start."
    assert refusals == [None, None, full, full]
    run = client.get(f"/api/evaluations/{run_id}").json()
    assert (run["status"], run["scores"], run["claims_worked"]) == ("stopped", None, 2)
    assert len(stub_judge.asked) == asked

    assert player.next_evaluation(round_id) is None
    verdict = player.verdict(round_id)
    why = "The round reached its spending limit in its evaluations."
    assert (verdict["kept"], verdict["why"]) == (False, why)
    assert player.versions() == ["current", "rolled_back"]
    # The improver still finishes with its recipe.
    assert player.get(round_id)["stage"] == "verdict"


def test_first_evaluations_cut_short_stop_the_round(player, few, limit):
    few(3, 2)
    limit(0.1)
    round_id = player.start()["round_id"]
    player.evaluate(player.next_evaluation(round_id), cost=0.06)
    assert player.next_evaluation(round_id) is None
    stopped = player.get(round_id)
    assert stopped["stage"] == "stopped"
    assert stopped["problem"] == (
        "The round reached its spending limit during its first evaluations."
    )


def test_first_evaluations_that_would_go_over(player, few, limit, evaluation):
    """What the agent spent on other runs says what the round's are likely to cost."""
    few(3, 2)
    player.evaluate(evaluation(), cost=0.02)
    limit(0.1)
    round_id = player.start()["round_id"]
    assert player.next_evaluation(round_id) is None
    stopped = player.get(round_id)
    assert stopped["problem"] == (
        "The first evaluations would go over the round's spending limit."
    )
    assert (stopped["stage"], stopped["version"]) == ("stopped", None)


def test_a_free_model_spends_nothing(player, few, limit, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    few(1, 1)
    limit(0)
    round_id = player.start()["round_id"]
    # With a limit of nothing, not even a free claim starts.
    assert player.evaluate(player.next_evaluation(round_id), cost=0)[0]
    player.client.post(f"/api/rounds/{round_id}/stop")
    limit(0.01)
    round_id = player.ready(cost=0)
    assert player.get(round_id)["cost"] == 0
    free = {"model": "openrouter/free", "reasoning_effort": "default"}
    player.change(round_id, {**CHANGE, **free})
    player.evaluations(round_id, cost=0)
    assert "no grade" in player.verdict(round_id)["why"]

"""What the improver reads, and what it never sees."""

import json

import pytest

from backend.documents import contents
from backend.tests.judging import reply
from backend.tests.playing import CHANGE, INSTRUCTIONS, labels


@pytest.fixture
def results(client):
    def read(round_id):
        response = client.get(f"/api/rounds/{round_id}/results")
        assert response.status_code == 200
        return response.json()

    return read


def test_the_claims_to_learn_from(player, few, results, stub_judge):
    """The two wrong ones, and the five right ones with the lowest grades."""
    few(9, 1)
    scores = iter([2.5, 2.6, 2.9, 0.4, 2.0, 1.1, 2.8, 0.9, 1.5])
    by_reason = {}

    def grade(state):
        reason = state["agent"]["rationale"]
        if "-E1" not in reason:
            return reply()
        by_reason[reason] = next(scores)
        return reply(score=by_reason[reason], grounds=0.2, section=0.7)

    stub_judge.answer = grade
    read = results(player.ready(wrong=2))
    handlers = labels("evaluation")

    given = {
        reason.split(" for ")[1].split("-E")[0]: score
        for reason, score in by_reason.items()
    }
    wrong = {each["claim_id"] for each in read["wrong"]}
    assert len(wrong) == 2
    right = sorted((score, claim) for claim, score in given.items())
    lowest = [claim for _, claim in right if claim not in wrong][:5]
    assert [each["claim_id"] for each in read["explained_least_well"]] == lowest

    for each in read["wrong"] + read["explained_least_well"]:
        handler = handlers[each["claim_id"]]
        assert each["handler"] == {
            name: handler[name]
            for name in ("decision", "payout", "reason", "reference")
        }
        assert each["agent"]["reason"].startswith("The agent's reason for CLM-")
        assert each["agent"]["section"] == "3. Trip Delay"
        assert each["judge"]["score"] == given[each["claim_id"]]
        assert each["judge"]["same_grounds"] == 0.2
        assert each["judge"]["same_section"] == 0.7
        assert each["summary"]


def test_nothing_of_the_held_out_set_but_its_scores(player, results):
    """With every claim of both sets, and some wrong in each."""
    read = results(player.ready(wrong=3))
    assert read["scores"]["held_out"]["accuracy"] == pytest.approx(22 / 25)
    text = json.dumps(read)
    held_out = labels("held_out")
    assert len(held_out) == 25
    for claim_id, label in held_out.items():
        assert claim_id not in text
        assert json.dumps(label["reason"])[1:-1] not in text
    # The same search finds what it should of the evaluation set.
    assert sum(claim_id in text for claim_id in labels("evaluation")) == 3 + 5


def test_the_rest_of_what_it_reads(client, player, few, results):
    few(2, 1)
    round_id = player.ready(wrong=1)
    read = results(round_id)
    assert read["current_version"]["version"] == 1
    instructions = client.get("/api/configurations/1").json()["instructions"]
    # The contents are apart, so a change to the instructions doesn't repeat them.
    assert read["current_version"]["instructions"] == instructions
    assert read["contents_added_to_the_instructions"] == contents()
    assert read["earlier_rounds"] == []
    settings = client.get("/api/settings").json()
    assert read["objectives_on_the_held_out_set"] == settings["objectives"]
    assert read["noise"] == settings["noise"]
    assert read["tolerance"] == settings["tolerance"]
    assert read["models_allowed"] == settings["models"]
    assert "none gets worse by more than its tolerance" in read["rule"]
    spent = player.get(round_id)["cost"]
    assert read["spending_limit_left"] == pytest.approx(0.5 - spent)


def test_the_earlier_rounds(player, few, results):
    few(1, 1)
    first = player.ready()
    player.propose(first)
    player.review(first, "reject", "Too long.")
    player.change(first, {**CHANGE, "reason": "Shorter."})
    player.evaluations(first)
    player.verdict(first)
    player.finish(first)
    second = player.ready()
    [earlier] = results(second)["earlier_rounds"]
    assert (earlier["round_id"], earlier["version"]) == (1, 2)
    assert earlier["reason"] == "Shorter."
    assert earlier["reasoning_effort"] == "medium"
    assert earlier["kept"] is False
    assert earlier["why"] == "Nothing improved by more than the noise."
    assert earlier["held_out_before"]["accuracy"] == 1
    assert earlier["rejected_because"] == ["Too long."]
    assert results(first)["earlier_rounds"] == []


def test_after_a_kept_version_it_reads_the_new_one(player, few, results):
    few(1, 1)
    round_id = player.ready(wrong=1)
    player.change(round_id)
    player.evaluations(round_id)
    player.verdict(round_id)
    read = results(round_id)
    assert read["current_version"]["version"] == 2
    assert read["current_version"]["instructions"] == INSTRUCTIONS
    assert read["wrong"] == []


def test_there_is_nothing_to_read_for_a_round_that_isnt_there(client, player):
    player.start()
    missing = client.get("/api/rounds/2/results")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "There is no round 2."

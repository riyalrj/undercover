"""The improver's rounds, as the agent's service records them and handlers see them."""

import json

import httpx
import pytest
from sqlalchemy import update

from backend.database import ROOT, answers, connect
from backend.tests.playing import CHANGE, INSTRUCTIONS, RECIPE

FIRST_RECIPE = (ROOT / "backend" / "instructions" / "recipe.md").read_text("utf-8")


def recipes(client):
    return client.get("/api/recipes").json()


def sets_of(client, run_ids):
    """Return the version and the set of each evaluation."""
    runs = [client.get(f"/api/evaluations/{run_id}").json() for run_id in run_ids]
    return [(run["version"], run["claim_set"]) for run in runs]


def test_before_any_round(client):
    assert client.get("/api/rounds").json() == []
    missing = client.get("/api/rounds/1")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "There is no round 1."
    [recipe] = recipes(client)
    assert recipe["recipe"] == FIRST_RECIPE
    assert (recipe["version"], recipe["current"]) == (1, True)
    assert (recipe["proposed_by"], recipe["changes"]) == ("Our team", [])


def test_the_first_recipe_is_the_labs(client):
    cells = json.loads((ROOT / "labs/week2day5.ipynb").read_text("utf-8"))["cells"]
    sources = ["".join(cell["source"]) for cell in cells]
    [cell] = [source for source in sources if source.startswith('RECIPE = """')]
    assert FIRST_RECIPE.strip() in cell


def test_a_round_from_the_start_to_a_new_version(client, player, few):
    few(3, 2)
    first = player.start()
    round_id = first["round_id"]
    assert (first["stage"], first["recipe"]) == ("first_evaluations", FIRST_RECIPE)
    run_ids = player.evaluations(round_id, wrong=1)
    assert sets_of(client, run_ids) == [
        (1, "evaluation"),
        (1, "held_out"),
        (1, "held_out"),
    ]
    assert player.get(round_id)["stage"] == "improving"

    player.propose(round_id)
    waiting = player.get(round_id)
    assert waiting["stage"] == "change_waiting"
    proposal = waiting["proposal"]
    assert (proposal["number"], proposal["text"]) == (1, INSTRUCTIONS)
    assert (proposal["model"], proposal["model_before"]) == ("openai/gpt-6-luna",) * 2
    efforts = (proposal["reasoning_effort_before"], proposal["reasoning_effort"])
    assert efforts == ("low", "medium")
    assert {line["kind"] for line in proposal["changes"]} >= {"added", "removed"}
    player.review(round_id, reason="Worth trying.")
    assert player.versions() == ["current", "in_test"]

    run_ids = player.evaluations(round_id, wrong=0)
    assert sets_of(client, run_ids) == [
        (2, "evaluation"),
        (2, "held_out"),
        (2, "held_out"),
    ]
    verdict = player.verdict(round_id)
    assert (verdict["version"], verdict["kept"]) == (2, True)
    assert verdict["why"] == "Accuracy improved by more than the noise."
    assert verdict["current_version"] == 2
    assert player.get(round_id)["stage"] == "verdict"
    assert player.versions() == ["replaced", "current"]


def test_a_new_recipe_and_a_second_round(client, player, few):
    few(1, 2)
    round_id = player.ready(wrong=1)
    player.change(round_id)
    player.evaluations(round_id)
    player.verdict(round_id)
    player.propose(round_id, RECIPE)
    waiting = player.get(round_id)
    assert waiting["stage"] == "recipe_waiting"
    assert waiting["proposal"]["model_before"] is None
    assert len(recipes(client)) == 1
    player.review(round_id)
    player.finish(round_id)
    newest, oldest = recipes(client)
    assert (newest["version"], newest["recipe"]) == (2, RECIPE["text"])
    assert (newest["current"], oldest["current"]) == (True, False)
    assert newest["proposed_by"] == "The improver"
    assert newest["approved_by"] == "Dana Whitfield"
    assert newest["changes"]

    [summary] = client.get("/api/rounds").json()
    assert (summary["stage"], summary["version"]) == ("finished", 2)
    assert summary["reason"] == CHANGE["reason"]
    assert summary["held_out_before"]["accuracy"] == pytest.approx(0.5)
    assert summary["held_out_after"]["accuracy"] == 1
    assert (summary["started_by"], summary["stopped_by"]) == ("Dana Whitfield", None)
    assert summary["ended_at"]
    assert [
        (review["kind"], review["decision"], review["reason"], review["handler_name"])
        for review in summary["reviews"]
    ] == [
        ("change", "approve", "", "Dana Whitfield"),
        ("recipe", "approve", "", "Dana Whitfield"),
    ]

    # The next round starts from the version and the recipe that the last one left.
    second = player.start()
    assert second["stage"] == "improving"
    assert (second["based_on"], second["recipe_version"]) == (2, 2)
    assert second["recipe"] == RECIPE["text"]
    assert second["thread_id"] != player.get(round_id)["thread_id"]
    assert [each["round_id"] for each in client.get("/api/rounds").json()] == [2, 1]


def test_a_round_runs_only_the_evaluations_that_are_missing(client, player, few):
    few(1, 1)
    round_id = player.start()["round_id"]
    player.evaluate(player.next_evaluation(round_id))
    client.post(f"/api/rounds/{round_id}/stop")
    run_ids = player.evaluations(player.start()["round_id"])
    assert sets_of(client, run_ids) == [(1, "held_out"), (1, "held_out")]


def test_scores_count_only_whole_sets_that_rounds_ran(client, player, few, evaluation):
    few(2, 2)
    with connect() as db:
        db.execute(update(answers).values(tiny=True))
    player.finish(player.ready(wrong=1))
    before = client.get("/api/configurations").json()
    assert before[0]["held_out"]["accuracy"] == 0.5

    player.evaluate(evaluation(claim_set="held_out"), wrong=2)
    player.evaluate(evaluation(claim_set="held_out", tiny=True), wrong=2)
    player.start()
    stopped = evaluation(claim_set="held_out")
    client.post("/api/runs/stop")
    assert client.get("/api/configurations").json() == before
    listed = client.get("/api/evaluations").json()
    assert [run["round_id"] for run in listed] == [None, None, None, 1, 1, 1]
    assert (listed[0]["run_id"], listed[0]["status"]) == (stopped, "stopped")


def test_a_version_is_compared_on_its_averages(player, few):
    """One lucky run in two isn't enough."""
    few(1, 4)
    round_id = player.ready(wrong=2)
    player.change(round_id)
    player.evaluate(player.next_evaluation(round_id))
    player.evaluate(player.next_evaluation(round_id), wrong=1)
    player.evaluate(player.next_evaluation(round_id), wrong=3)
    verdict = player.verdict(round_id)
    assert verdict["held_out_after"]["accuracy"] == 0.5
    # It misses the objective of 60%.
    assert not verdict["kept"]
    assert player.versions() == ["current", "rolled_back"]


def test_a_version_without_a_grade_is_rolled_back(player, few, stub_judge):
    few(1, 1)
    round_id = player.ready(wrong=1)
    player.change(round_id)
    stub_judge.answer = lambda _: httpx.Response(400, json={"error": {}})
    player.evaluations(round_id)
    verdict = player.verdict(round_id)
    assert verdict["held_out_after"]["grade"] is None
    assert "no grade" in verdict["why"]
    assert player.versions() == ["current", "rolled_back"]


def test_a_rejection_changes_nothing_and_another_proposal_can_follow(player, few):
    few(1, 1)
    round_id = player.ready()
    player.propose(round_id)
    player.review(round_id, "reject", "Too long.")
    round_now = player.get(round_id)
    assert (round_now["stage"], round_now["proposal"]) == ("improving", None)
    assert round_now["reviews"][0]["reason"] == "Too long."
    assert player.versions() == ["current"]

    player.propose(round_id, {**CHANGE, "reason": "Shorter."})
    assert player.get(round_id)["proposal"]["number"] == 2
    late = player.review(round_id, number=1, refused=True)
    assert late == "That proposal was answered already, and another one is waiting."
    player.review(round_id)
    again = player.review(round_id, number=2, refused=True)
    assert again == "This round has nothing waiting for an answer."
    assert player.versions() == ["current", "in_test"]


def test_a_rejection_needs_a_reason(client, agent, player, few):
    few(1, 1)
    round_id = player.ready()
    player.propose(round_id)
    answer = {"number": 1, "decision": "reject", "reason": " "}
    refused = client.post(f"/api/rounds/{round_id}/approval", json=answer)
    assert refused.status_code == 422
    assert agent.asked == []


def test_an_answer_goes_to_the_agents_service_with_the_handler(client, agent, player):
    round_id = player.start()["round_id"]
    answer = {"number": 1, "decision": "reject", "reason": "Too long."}
    asked = client.post(f"/api/rounds/{round_id}/approval", json=answer)
    assert asked.status_code == 202
    assert agent.asked[0][1] == f"http://agent/rounds/{round_id}/approval"
    assert agent.settings == {**answer, "handler_id": "HND-01"}
    assert player.get(round_id)["reviews"] == []

    busy = "The agent is already working through a dispatch."
    agent.reply = httpx.Response(409, json={"detail": busy})
    refused = client.post(f"/api/rounds/{round_id}/approval", json=answer)
    assert (refused.status_code, refused.json()["detail"]) == (409, busy)


def test_a_start_goes_to_the_agents_service(client, agent):
    assert client.post("/api/rounds").status_code == 202
    assert agent.asked[0][1] == "http://agent/rounds"
    assert agent.settings == {"handler_id": "HND-01"}


def test_only_one_round_is_open(client, agent, player):
    player.start()
    open_already = "Round 1 is still open. Finish it or stop it first."
    refused = client.post("/api/rounds")
    assert (refused.status_code, refused.json()["detail"]) == (409, open_already)
    assert agent.asked == []
    assert player.start(refused=True) == open_already


def test_marcus_can_look_but_not_act(client, agent, player, as_marcus):
    player.start()
    for path in ("", "/1/stop"):
        refused = client.post(f"/api/rounds{path}", headers=as_marcus)
        assert refused.status_code == 403
    answer = {"number": 1, "decision": "approve", "reason": ""}
    refused = client.post("/api/rounds/1/approval", json=answer, headers=as_marcus)
    assert refused.status_code == 403
    assert "needs a handler who can sign off" in refused.json()["detail"]
    assert agent.asked == []
    assert player.get(1)["stage"] == "first_evaluations"


def test_what_the_backend_refuses_of_a_proposal(player, few):
    few(1, 1)
    round_id = player.ready()
    for other in ({"model": "openai/gpt-5"}, {"reasoning_effort": "high"}):
        refused = player.propose(round_id, {**CHANGE, **other}, refused=True)
        assert "isn't a model we allow" in refused
    nothing_yet = "There's no new version to evaluate. Propose a change first."
    assert player.next_evaluation(round_id, refused=True) == nothing_yet
    assert "Propose a change first" in player.verdict(round_id, refused=True)
    player.change(round_id)
    second = player.propose(round_id, refused=True)
    assert second == "This round has already tried a version."


def test_a_round_that_proposes_nothing(player, few):
    few(1, 1)
    round_id = player.ready()
    player.finish(round_id)
    finished = player.get(round_id)
    assert (finished["stage"], finished["version"]) == ("finished", None)
    assert (finished["kept"], finished["why"], finished["problem"]) == (None,) * 3
    assert player.versions() == ["current"]


def test_a_version_that_was_never_evaluated_is_rolled_back(player, few):
    few(1, 1)
    round_id = player.ready()
    player.change(round_id)
    player.finish(round_id)
    assert player.get(round_id)["why"] == "The improver finished without evaluating it."
    assert player.versions() == ["current", "rolled_back"]


def test_a_round_that_fails_says_why(player):
    round_id = player.start()["round_id"]
    player.finish(round_id, "ModelError: No credit.")
    failed = player.get(round_id)
    assert (failed["stage"], failed["problem"]) == ("stopped", "ModelError: No credit.")


def test_a_round_keeps_the_settings_it_started_with(client, player, few):
    few(1, 1)
    round_id = player.ready(wrong=1)
    settings = client.get("/api/settings").json()
    changed = {**settings, "round_spending_limit": 0, "agents": 3}
    changed["objectives"] = {"accuracy": 1, "grade": 3}
    client.put("/api/settings", json=changed)
    player.change(round_id)
    [run_id, *_] = player.evaluations(round_id)
    assert client.get(f"/api/evaluations/{run_id}").json()["agents"] == 25
    assert player.verdict(round_id)["kept"]
    assert player.get(round_id)["spending_limit"] == 0.5


def test_how_far_the_evaluations_have_got(player, few):
    few(3, 2)
    round_id = player.start()["round_id"]
    assert player.get(round_id)["evaluation"] is None
    first = player.next_evaluation(round_id)
    going = {"run_id": first, "number": 1, "claims_worked": 0, "claims_in_total": 3}
    assert player.get(round_id)["evaluation"] == going
    player.evaluate(first)
    assert player.get(round_id)["evaluation"] == {**going, "claims_worked": 3}
    second = player.next_evaluation(round_id)
    going = {"run_id": second, "number": 2, "claims_worked": 0, "claims_in_total": 2}
    assert player.get(round_id)["evaluation"] == going
    player.evaluate(second)
    player.evaluations(round_id)
    assert player.get(round_id)["evaluation"] is None


def test_stopped_before_its_verdict_a_round_changes_nothing(client, player, few):
    few(2, 2)
    round_id = player.ready()
    player.change(round_id)
    run_id = player.next_evaluation(round_id)
    first, second = client.get(f"/api/runs/{run_id}/claims").json()
    url = f"/api/claims/{first['claim_id']}"
    client.post(f"{url}/start", json={"thread_id": "one"})
    assert client.post(f"/api/rounds/{round_id}/stop").status_code == 200

    stopped = player.get(round_id)
    assert (stopped["stage"], stopped["kept"]) == ("stopped", False)
    assert stopped["why"] == "The round was stopped before its verdict."
    assert stopped["stopped_by"] == "Dana Whitfield"
    assert player.versions() == ["current", "rolled_back"]

    # No more claims start, and the one in hand goes no further.
    start = client.post(
        f"/api/claims/{second['claim_id']}/start", json={"thread_id": "two"}
    )
    assert (
        start.json()["detail"] == "Its round is over, so no more of its claims start."
    )
    for steps in ([], [{"title": "Read the claim", "detail": ""}]):
        refused = client.post(f"{url}/steps", json={"steps": steps})
        assert (refused.status_code, refused.json()["detail"]) == (
            409,
            "This claim's round is over.",
        )
    # The step in hand when it stopped is still in the record.
    assert len(client.get(f"{url}/steps").json()) == 1

    # What it had in hand is still paid for, and the run stays stopped.
    tokens = {"input_tokens": 10, "output_tokens": 1}
    spent = {"run_id": run_id, "seconds": 1, "cost": 0.1, **tokens}
    cost = stopped["cost"]
    assert client.post(f"{url}/work", json=spent).status_code == 201
    work = {"cost": 0.2, **tokens}
    assert client.post(f"/api/rounds/{round_id}/work", json=work).status_code == 201
    assert player.get(round_id)["cost"] == pytest.approx(cost + 0.3)
    assert client.post(f"/api/runs/{run_id}/finish").json() == ["one"]
    run = client.get(f"/api/evaluations/{run_id}").json()
    assert (run["status"], run["scores"]) == ("stopped", None)

    # Nothing more of the round is recorded.
    over = f"Round {round_id} is over."
    assert player.next_evaluation(round_id, refused=True) == over
    assert player.propose(round_id, refused=True) == over
    assert player.review(round_id, number=2, refused=True) == over
    assert player.verdict(round_id, refused=True) == over
    again = client.post(f"/api/rounds/{round_id}/stop")
    assert (again.status_code, again.json()["detail"]) == (409, over)
    player.finish(round_id, "Too late.")
    assert player.get(round_id)["problem"] is None


def test_stopped_after_its_verdict_a_round_keeps_it(client, player, few):
    few(1, 1)
    round_id = player.ready(wrong=1)
    player.change(round_id)
    player.evaluations(round_id)
    player.verdict(round_id)
    player.propose(round_id, RECIPE)
    client.post(f"/api/rounds/{round_id}/stop")
    stopped = player.get(round_id)
    assert (stopped["stage"], stopped["kept"]) == ("stopped", True)
    assert stopped["proposal"] is None
    assert player.versions() == ["replaced", "current"]
    assert len(recipes(client)) == 1


def test_after_a_restart_a_waiting_round_carries_on(client, player, few):
    few(1, 1)
    round_id = player.ready()
    player.propose(round_id)
    client.post("/api/runs/stop")
    assert player.get(round_id)["stage"] == "change_waiting"
    player.review(round_id)
    run_id = player.next_evaluation(round_id)
    client.post("/api/runs/stop")
    stopped = player.get(round_id)
    assert stopped["stage"] == "stopped"
    assert stopped["problem"] == (
        "The agent's service stopped while the round was working."
    )
    assert player.versions() == ["current", "rolled_back"]
    run = client.get(f"/api/evaluations/{run_id}").json()
    assert run["status"] == "stopped"


def test_a_claim_outside_a_round_is_not_held_back(client, evaluation):
    run_id = evaluation()
    [first, *_] = client.get(f"/api/runs/{run_id}/claims").json()
    for claim_id in ("CLM-1001", first["claim_id"]):
        url = f"/api/claims/{claim_id}"
        started = client.post(f"{url}/start", json={"thread_id": "one"})
        assert started.status_code == 200
        assert client.post(f"{url}/steps", json={"steps": []}).status_code == 201

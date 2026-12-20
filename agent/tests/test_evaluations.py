"""Evaluations, from the start to the scores, with a stub model for each copy."""

import json

import pytest
from fastapi.testclient import TestClient
from langchain_core.exceptions import ModelRateLimitError
from langchain_core.runnables import RunnableConfig

from agent import api, dispatcher, main, service
from agent.tests import dashboard

TINY = ["CLM-1104", "CLM-1106", "CLM-1110", "CLM-1112", "CLM-1114"]


def queue():
    """Everything the queue page shows, apart from the evaluations."""
    return dashboard.get("/api/claims"), dashboard.get("/api/dispatches/latest")


def newest():
    run_id = dashboard.get("/api/evaluations")[0]["run_id"]
    return dashboard.get(f"/api/evaluations/{run_id}")


def saved(thread_id):
    """Say whether the agent has saved progress on this thread."""
    config: RunnableConfig = {"configurable": {"thread_id": thread_id}}
    return main.progress().get_tuple(config) is not None


def wait():
    """Wait for the run that is going to finish."""
    with service.running.lock:
        pass


@pytest.fixture
def threads(monkeypatch):
    """Note the thread of each claim that is started."""
    started, start = {}, main.start

    def note(claim_id):
        claim = start(claim_id)
        started.setdefault(claim_id, []).append(claim["thread_id"])
        return claim

    monkeypatch.setattr(main, "start", note)
    return started


def test_an_evaluation_leaves_the_queue_as_it_was(team, only, script, decision):
    only("CLM-1001", "CLM-1002", "CLM-1008")
    team({"CLM-1008": script(decision("approve", 2240))})
    dispatcher.dispatch(2)
    before = queue()
    members = team()
    dispatcher.evaluate(3, "evaluation", tiny=False)
    assert queue() == before
    result = newest()
    assert result["status"] == "finished"
    assert len(members) == result["claims_worked"] == 3
    assert result["scores"]["straight_through_rate"] == 1


def test_the_tiny_held_out_claims_are_worked(team):
    members = team()
    dispatcher.evaluate(5, "held_out", tiny=True)
    run_id = newest()["run_id"]
    assert sorted(members) == [f"{claim_id}-E{run_id}" for claim_id in TINY]
    assert newest()["agents"] == 5
    assert {claim["claim_id"] for claim in dashboard.get("/api/claims")}.isdisjoint(
        members
    )


def test_the_original_claims_are_untouched(team):
    team()
    dispatcher.evaluate(5, "evaluation", tiny=True)
    for claim in newest()["claims"]:
        assert dashboard.get(f"/api/claims/{claim['claim_id']}/steps") != []
        assert dashboard.get(f"/api/claims/{claim['copy_of']}/steps") == []


def test_every_copy_is_finished_with_and_its_progress_cleared(
    team, only, script, decision, threads
):
    only("CLM-1001", "CLM-1002", "CLM-1008")
    unsure = "I'm not sure."
    team(
        {
            "CLM-1002-E1": script(unsure, unsure),
            "CLM-1008-E1": script(decision("approve", 2240)),
        }
    )
    dispatcher.evaluate(2, "evaluation", tiny=False)
    statuses = {each["claim_id"]: each["status"] for each in newest()["claims"]}
    assert statuses == {
        "CLM-1001-E1": "decided",
        "CLM-1002-E1": "needs_handler",
        "CLM-1008-E1": "awaiting_sign_off",
    }
    assert newest()["status"] == "finished"
    assert newest()["claims_worked"] == 3
    assert [len(threads[claim_id]) for claim_id in sorted(threads)] == [1, 2, 1]
    assert not any(saved(thread) for each in threads.values() for thread in each)
    with pytest.raises(api.Refused, match="can't be signed off"):
        dashboard.post("/api/claims/CLM-1008-E1/sign-off", {})


def test_what_the_agent_reads_never_says_that_it_is_a_copy(
    team, only, script, decision
):
    only("CLM-1001")
    reading = [("read_claim", {}), ("read_policy", {}), ("read_claim_history", {})]
    real, copy = (script(reading, decision("decline", 0)) for _ in range(2))
    team({"CLM-1001": real, "CLM-1001-E1": copy})
    dispatcher.evaluate(1, "evaluation", tiny=False)
    main.work("CLM-1001", main.current_setup())

    def read(llm):
        [_, conversation] = llm.seen
        [claim, policy, history] = [json.loads(m.text) for m in conversation[-3:]]
        return claim.pop("claim_id"), claim.pop("thread_id"), claim, policy, history

    assert read(copy)[0] == "CLM-1001-E1"
    assert read(copy)[2:] == read(real)[2:]


@pytest.mark.usefixtures("running_service")
def test_a_copy_whose_model_stays_busy_counts_as_a_referral(
    team, only, script, threads
):
    only("CLM-1001", "CLM-1002")
    limited = [ModelRateLimitError("429")] * dispatcher.ATTEMPTS
    team({"CLM-1001-E1": script(("read_claim", {}), *limited)})
    dashboard.post(
        "/api/evaluations", {"agents": 2, "claim_set": "evaluation", "tiny": False}
    )
    wait()
    result = newest()
    assert result["status"] == "finished"
    assert result["claims"][0]["decision"] is None
    assert result["claims"][0]["correct"] is False
    assert result["claims"][0]["cost_of_mistake"] == 50
    assert result["scores"]["straight_through_rate"] == 0.5
    assert not saved(threads["CLM-1001-E1"][0])


@pytest.mark.parametrize(
    ("first", "second"),
    [("dispatches", "evaluations"), ("evaluations", "dispatches")],
)
@pytest.mark.usefixtures("running_service")
def test_a_dispatch_and_an_evaluation_never_run_together(
    team, only, blocked, first, second
):
    only("CLM-1001")
    settings = {
        "dispatches": {"agents": 2},
        "evaluations": {"agents": 2, "claim_set": "evaluation", "tiny": False},
    }
    busy = {"dispatches": "a dispatch", "evaluations": "an evaluation"}
    team(other=lambda: blocked.llm)
    dashboard.post(f"/api/{first}", settings[first])
    blocked.started.wait(10)
    with pytest.raises(api.Refused, match=f"working through {busy[first]}"):
        dashboard.post(f"/api/{second}", settings[second])
    blocked.carry_on.set()
    wait()


def test_an_evaluation_that_was_stopped(team, only, script, threads):
    only("CLM-1001", "CLM-1002")
    team({"CLM-1001-E1": script(("read_claim", {}), KeyboardInterrupt())})
    with pytest.raises(KeyboardInterrupt):
        dispatcher.evaluate(1, "evaluation", tiny=False)
    left = threads["CLM-1001-E1"][0]
    assert saved(left)

    with TestClient(service.app):
        assert newest()["status"] == "stopped"
    assert not saved(left)
    copies = newest()["claims"]
    members = team()
    dispatcher.dispatch(2)
    assert sorted(members) == ["CLM-1001", "CLM-1002"]
    assert newest()["claims"] == copies

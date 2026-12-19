"""A dispatch over many claims at once, with a stub model for each claim."""

import json
import time
from functools import cache
from threading import Condition, Thread

import httpx
import pytest
from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError

from agent import dispatcher, graph, main
from agent.tests import dashboard
from backend.database import ROOT

LIMITED = ModelRateLimitError("429 Too Many Requests")
SLOW = ModelTimeoutError("no reply")
UNSURE = "I'm not sure."


def claim(claim_id="CLM-1001"):
    return dashboard.get(f"/api/claims/{claim_id}")


def statuses():
    return {each["claim_id"]: each["status"] for each in dashboard.get("/api/claims")}


def titles(claim_id="CLM-1001"):
    return [step["title"] for step in dashboard.get(f"/api/claims/{claim_id}/steps")]


def latest():
    return dashboard.get("/api/dispatches/latest")


def start(claim_id):
    dashboard.post(f"/api/claims/{claim_id}/start", {"thread_id": f"{claim_id} thread"})


class Crowd:
    """Counts the claims that are with a model at the same moment.

    The first claims wait until as many as expected are there, however slow the machine.
    """

    def __init__(self):
        self.change = Condition()
        self.members = {}
        self.expected = 1
        self.now = self.most = 0

    def replies(self, messages):
        with self.change:
            self.now += 1
            self.most = max(self.most, self.now)
            self.change.notify_all()
            self.change.wait_for(lambda: self.most >= self.expected, timeout=30)
        time.sleep(0.1)  # Time for one too many to join.
        with self.change:
            self.now -= 1
        yield from messages


@pytest.fixture
def crowd(team, script, decision):
    """Make every claim's model take its time, and count how many are at work."""
    crowd = Crowd()

    def declines_slowly():
        llm = script(decision("decline", 0))
        llm.replies = crowd.replies(llm.replies)
        return llm

    crowd.members = team(other=declines_slowly)
    return crowd


def test_never_more_than_n_claims_at_once(crowd):
    crowd.expected = 3
    dispatcher.dispatch(3)
    assert crowd.most == 3
    assert set(statuses().values()) == {"decided"}
    assert latest()["status"] == "finished"
    assert latest()["agents"] == 3


def test_the_order_of_the_claims(crowd):
    for claim_id in ("CLM-1020", "CLM-1002"):
        start(claim_id)
    dispatcher.dispatch(1)
    assert crowd.most == 1

    filed = json.loads((ROOT / "data" / "claims.json").read_text("utf-8"))
    filed.sort(key=lambda each: (each["submitted_on"], each["claim_id"]))
    oldest_first = [each["claim_id"] for each in filed]
    in_progress = ["CLM-1002", "CLM-1020"]
    waiting = [each for each in oldest_first if each not in in_progress]
    assert list(crowd.members) == in_progress + waiting
    assert [each["claim_id"] for each in latest()["claims"]] == in_progress + waiting


def test_a_busy_model_is_waited_for(team, only, script, decision):
    only("CLM-1001", "CLM-1002")
    llm = script(
        ("read_claim", {}),
        LIMITED,
        ("read_policy", {}),
        SLOW,
        decision("decline", 0),
    )
    team({"CLM-1001": llm})
    start("CLM-1001")
    dispatcher.dispatch(2)
    assert claim()["status"] == "decided"
    assert claim()["failures"] == 0
    assert claim()["thread_id"] == "CLM-1001 thread"
    assert titles() == [
        "Read the claim",
        "Read the claim: result",
        "Read the policy",
        "Read the policy: result",
        "Record the decision",
        "Record the decision: result",
    ]


def test_a_model_that_stays_busy(team, only, script, decision, capsys):
    only("CLM-1001", "CLM-1002", "CLM-1003")
    waits = [LIMITED] * dispatcher.ATTEMPTS
    llm = script(("read_claim", {}), *waits, decision("decline", 0))
    team({"CLM-1001": llm})
    dispatcher.dispatch(2)
    assert statuses() == {
        "CLM-1001": "in_progress",
        "CLM-1002": "decided",
        "CLM-1003": "decided",
    }
    assert latest()["status"] == "finished"
    problem = "still in progress. ModelRateLimitError: 429 Too Many Requests"
    assert f"CLM-1001: {problem}" in capsys.readouterr().out
    thread_id = claim()["thread_id"]

    dispatcher.dispatch(2)
    assert claim()["status"] == "decided"
    assert claim()["failures"] == 0
    assert claim()["thread_id"] == thread_id
    assert titles().count("Read the claim") == 1
    assert [each["claim_id"] for each in latest()["claims"]] == ["CLM-1001"]


def test_a_claim_that_fails_is_tried_once_more(team, only, script, decision):
    only("CLM-1001", "CLM-1002", "CLM-1003")
    team(
        {
            "CLM-1001": script(UNSURE, decision("approve", 420)),
            "CLM-1002": script(UNSURE, UNSURE, "Not reached."),
        }
    )
    dispatcher.dispatch(2)
    assert statuses() == {
        "CLM-1001": "decided",
        "CLM-1002": "needs_handler",
        "CLM-1003": "decided",
    }
    assert claim()["failures"] == 1
    assert claim()["payment"]["amount"] == 420


def test_a_claim_that_had_already_failed_once(team, only, script, decision):
    only("CLM-1001")
    llm = script(UNSURE, UNSURE, decision("decline", 0))
    team({"CLM-1001": llm})
    main.work("CLM-1001", main.current_setup())
    dispatcher.dispatch(1)
    assert statuses() == {"CLM-1001": "needs_handler"}
    assert len(llm.seen) == 2


def test_a_claim_that_cannot_be_settled_holds_nothing_up(team, only, monkeypatch):
    only("CLM-1001", "CLM-1002", "CLM-1003")
    team()
    settle = main.settle

    def unreachable(claim_id, problem):
        if claim_id == "CLM-1001":
            raise httpx.ConnectError("Connection refused")
        return settle(claim_id, problem)

    monkeypatch.setattr(main, "settle", unreachable)
    dispatcher.dispatch(2)
    assert set(statuses().values()) == {"decided"}
    assert latest()["status"] == "finished"


def test_a_claim_over_the_limit_holds_nothing_up(team, only, script, decision):
    only("CLM-1001", "CLM-1008")
    team({"CLM-1008": script(decision("approve", 2240))})
    dispatcher.dispatch(1)
    assert statuses() == {"CLM-1001": "decided", "CLM-1008": "awaiting_sign_off"}
    assert latest()["status"] == "finished"


def test_claims_worked_together_stay_apart(team, script, decision):
    def reads_then_declines():
        return script(("read_claim", {}), decision("decline", 0))

    members = team(other=reads_then_declines)
    dispatcher.dispatch(25)
    assert len(members) == 25
    for claim_id, llm in members.items():
        [first, last] = llm.seen
        assert [m.type for m in first] == ["system", "human"]
        read = json.loads(last[-1].text)
        assert read["claim_id"] == claim_id
        assert len(titles(claim_id)) == 4


def test_a_dispatch_skips_a_claim_that_is_being_paid(team, only, capsys):
    only("CLM-1001", "CLM-1002")
    team()
    start("CLM-1001")
    with main.locks["CLM-1001"]:
        dispatcher.dispatch(2)
        assert statuses() == {"CLM-1001": "in_progress", "CLM-1002": "decided"}
    assert "CLM-1001: skipped" in capsys.readouterr().out


def test_a_claim_decided_since_the_dispatch_started_is_left_alone(team, only, capsys):
    only("CLM-1001")
    members = team()
    run = dashboard.post("/api/runs/dispatches", {"agents": 1})
    main.work("CLM-1001", main.current_setup())
    members.clear()
    dispatcher.work_run(run["run_id"], 1)
    assert members == {}
    assert "CLM-1001: This claim has already been decided." in capsys.readouterr().out


def test_a_sign_off_waits_for_the_claim_to_be_put_down(team, script, decision):
    team({"CLM-1008": script(decision("approve", 2240))})
    main.work("CLM-1008", main.current_setup())
    dashboard.post("/api/claims/CLM-1008/sign-off", {})
    with main.locks["CLM-1008"]:
        resuming = Thread(target=main.resume, args=["CLM-1008"])
        resuming.start()
        resuming.join(0.2)
        assert claim("CLM-1008")["payment"] is None
    resuming.join()
    assert claim("CLM-1008")["payment"]["amount"] == 2240


def test_with_nothing_to_work(team, only):
    only()
    team()
    dispatcher.dispatch(3)
    assert latest()["status"] == "finished"
    assert latest()["claims"] == []


def test_an_error_in_the_dispatcher_itself_is_raised(monkeypatch):
    def broken(_):
        raise ValueError("broken")

    monkeypatch.setattr(dispatcher, "fan_out", broken)
    with pytest.raises(ValueError, match="broken"):
        dispatcher.dispatch(3)


def test_claims_that_start_together_share_one_pool(monkeypatch):
    opened = []

    @cache
    def slow_to_open():
        time.sleep(0.05)
        opened.append("pool")
        return opened

    monkeypatch.setattr(graph, "pool", slow_to_open)
    monkeypatch.setattr(graph, "PostgresSaver", lambda pool: pool)
    threads = [Thread(target=graph.progress) for _ in range(10)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert opened == ["pool"]

"""Grading the agent's explanations, with a stand-in for the judge."""

import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest
from openrouter import OpenRouter
from sqlalchemy import select

from backend import judge
from backend.database import answers, connect
from backend.tests.judging import reply


@pytest.fixture
def finish(client):
    """Finish an evaluation, and return it."""

    def run(run_id):
        assert client.post(f"/api/runs/{run_id}/finish").status_code == 200
        return client.get(f"/api/evaluations/{run_id}").json()

    return run


@pytest.fixture
def work_every_claim(client, evaluation, agent_on):
    """Start an evaluation, and decline every claim but those left undecided."""

    def work(undecided=(), **changes):
        run_id = evaluation(**changes)
        for claim in client.get(f"/api/evaluations/{run_id}").json()["claims"]:
            if claim["copy_of"] not in undecided:
                agent_on(run_id, claim["copy_of"], "decline")
        return run_id

    return work


def test_what_the_judge_is_sent(stub_judge, work_every_claim, finish):
    finish(work_every_claim(tiny=True))
    assert len(stub_judge.asked) == 5
    with connect() as db:
        query = select(answers).where(answers.c.claim_set == "evaluation")
        labels = {row.reason: row for row in db.execute(query)}
    for url, asked in stub_judge.asked:
        assert url == "https://openrouter.ai/api/alpha/decisions"
        assert asked["model"] == "typesafe/jev-1.13"
        assert list(asked["questions"]) == ["grade", "same_grounds", "same_section"]
        assert [level[:3] for level in asked["questions"]["grade"]["criteria"]] == [
            "F: ",
            "C: ",
            "B: ",
            "A: ",
        ]
        label = labels[asked["state"]["handler"]["reason"]]
        assert asked["state"]["handler"] == {
            "decision": label.decision,
            "reason": label.reason,
            "reference": label.reference,
        }
        assert asked["state"]["agent"] == {
            "decision": "decline",
            "rationale": f"Because of {label.claim_id}-E1. (3. Trip Delay)",
        }


def test_the_letter_is_the_most_likely_level(stub_judge, work_every_claim, finish):
    probabilities = (0.35, 0.15, 0.25, 0.25)
    stub_judge.answer = lambda _: reply(probabilities, 1.4, 0.8, 0.2)
    result = finish(work_every_claim(tiny=True))
    for claim in result["claims"]:
        assert claim["grade"] == {
            "letter": "F",
            "score": 1.4,
            "same_grounds": 0.8,
            "same_section": 0.2,
            "cost": 0.00003,
        }
    assert result["scores"]["grade"] == pytest.approx(1.4)


def test_claims_that_are_undecided_or_not_graded(
    client, stub_judge, work_every_claim, finish
):
    def answer(state):
        if "CLM-1002-" in state["agent"]["rationale"]:
            return httpx.Response(500, json={"error": {"code": 500, "message": "No"}})
        if "CLM-1003-" in state["agent"]["rationale"]:
            return httpx.Response(200, json={"answers": "something new"})
        return reply()

    stub_judge.answer = answer
    result = finish(work_every_claim(undecided=["CLM-1001"]))
    assert len(stub_judge.asked) == 24
    undecided, *failed, graded = result["claims"][:4]
    assert undecided["grade"] == {
        "letter": "F",
        "score": 0,
        "same_grounds": 0,
        "same_section": 0,
        "cost": 0,
    }
    assert [claim["grade"] for claim in failed] == [None, None]
    assert graded["grade"]["letter"] == "B"
    assert result["scores"]["grade"] == pytest.approx(22 * 2 / 23)
    assert result["judge_cost"] == pytest.approx(22 * 0.00003)
    assert result["scores"]["model_cost_per_claim"] == pytest.approx(24 * 0.003 / 25)


def test_an_evaluation_with_no_graded_claims(stub_judge, work_every_claim, finish):
    stub_judge.answer = lambda _: httpx.Response(402, json={"error": {"code": 402}})
    result = finish(work_every_claim(tiny=True))
    assert result["status"] == "finished"
    assert result["scores"]["grade"] is None
    assert result["scores"]["accuracy"] is not None
    assert result["judge_cost"] == 0


def test_nothing_is_graded_with_model_name(
    stub_judge, work_every_claim, finish, monkeypatch
):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    result = finish(work_every_claim(undecided=["CLM-1001"], tiny=True))
    assert stub_judge.asked == []
    assert {claim["grade"] for claim in result["claims"]} == {None}
    assert result["scores"]["grade"] is None


def test_only_an_evaluation_that_is_running_is_graded(
    client, stub_judge, work_every_claim, agent_on
):
    client.post("/api/runs/dispatches", json={"agents": 1})
    client.post("/api/runs/1/finish")
    run_id = work_every_claim(tiny=True)
    client.post("/api/runs/stop")
    client.post(f"/api/runs/{run_id}/finish")
    assert stub_judge.asked == []


class SlowJudge(BaseHTTPRequestHandler):
    """A judge over HTTP that leaves every fifth request without an answer."""

    asked = 0
    hanging = threading.Event()
    over = threading.Event()

    def do_POST(self):
        SlowJudge.asked += 1
        if SlowJudge.asked % 5 == 0:
            self.hanging.set()
            self.over.wait(30)
            return
        self.rfile.read(int(self.headers["content-length"]))
        body = reply().content
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        """Keep quiet."""


class Server(ThreadingHTTPServer):
    request_queue_size = 64
    daemon_threads = True


def test_a_judge_that_hangs(client, work_every_claim, finish, monkeypatch):
    server = Server(("127.0.0.1", 0), SlowJudge)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    real = OpenRouter(api_key="a key")
    monkeypatch.setattr(judge, "client", lambda: real)
    monkeypatch.setattr(judge, "ADDRESS", f"http://127.0.0.1:{server.server_port}")
    # A fifth of the real one, and the 20 seconds we allow with it.
    monkeypatch.setattr(judge, "TIMEOUT_MS", judge.TIMEOUT_MS // 5)
    run_id = work_every_claim()
    results = []
    began = time.monotonic()
    finishing = threading.Thread(target=lambda: results.append(finish(run_id)))
    finishing.start()
    assert SlowJudge.hanging.wait(10)
    start = {"thread_id": "a claim in the queue"}
    assert client.post("/api/claims/CLM-1001/start", json=start).is_success
    assert results == []
    finishing.join()
    assert time.monotonic() - began < 20 / 5
    SlowJudge.over.set()
    server.shutdown()
    assert SlowJudge.asked == 25
    ungraded = [claim for claim in results[0]["claims"] if not claim["grade"]]
    assert len(ungraded) == 5
    assert results[0]["scores"]["grade"] == 2

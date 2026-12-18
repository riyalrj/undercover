"""One run over the queue, with a stub for the queue agent and one for each claim."""

import time

import pytest

from agent import api, main
from agent.queue import run_queue, waiting

SLOW = TimeoutError("no reply")


def hand_over(claim_id):
    return "work_claim", {"claim_id": claim_id}


def status(claim_id):
    return api.get(f"/api/claims/{claim_id}")["status"]


def tool_results(llm):
    return [m.text for m in llm.seen[-1] if m.type == "tool"]


@pytest.fixture
def declined(script, decision):
    """Make a claim agent that declines its claim."""
    return lambda: script(decision("decline", 0), "Declined.")


@pytest.fixture
def failing(script):
    """Make a claim agent whose model never replies."""
    return lambda: script(*[SLOW] * 5)


def test_a_run_over_three_claims(models, script, declined, todos):
    queue = script(
        ("read_queue", {}),
        todos(CLM_1003="to_do", CLM_1001="to_do", CLM_1002="to_do"),
        hand_over("CLM-1003"),
        [todos(CLM_1003="done", CLM_1001="in_progress"), hand_over("CLM-1001")],
        hand_over("CLM-1002"),
        todos(CLM_1003="done", CLM_1001="done", CLM_1002="done"),
        "Worked three claims. All were declined.",
    )
    models(queue, declined(), declined(), declined())
    assert run_queue(3) == "Worked three claims. All were declined."

    run = api.get("/api/runs/latest")
    assert run["max_claims"] == 3
    assert run["summary"] == "Worked three claims. All were declined."
    assert run["finished_at"]
    assert run["todos"] == [
        {"content": "CLM-1003", "status": "done"},
        {"content": "CLM-1001", "status": "done"},
        {"content": "CLM-1002", "status": "done"},
    ]
    assert tool_results(queue)[2] == "CLM-1003: declined"
    assert len(waiting()) == 22


def test_the_cap(models, script, declined):
    queue = script(
        *[hand_over(f"CLM-100{number}") for number in (1, 2, 3)], "Worked two claims."
    )
    models(queue, declined(), declined())
    run_queue(2)
    assert tool_results(queue)[-1] == "This run works up to 2 claims. Leave CLM-1003."
    assert status("CLM-1003") == "waiting"
    assert len(waiting()) == 23


def test_a_failed_claim_does_not_stop_the_run(models, script, declined, failing):
    queue = script(
        hand_over("CLM-1001"),
        hand_over("CLM-1002"),
        hand_over("CLM-1001"),
        "Worked two claims.",
    )
    models(queue, failing(), declined(), declined())
    run_queue(2)
    assert tool_results(queue) == [
        "CLM-1001: failed, back in the queue. TimeoutError: no reply",
        "CLM-1002: declined",
        "CLM-1001: declined",
    ]
    assert len(waiting()) == 23


def test_a_second_failure_does_not_stop_the_run(models, script, declined, failing):
    queue = script(
        *[hand_over("CLM-1001")] * 3, hand_over("CLM-1002"), "Worked two claims."
    )
    models(queue, failing(), failing(), declined())
    run_queue(2)
    assert tool_results(queue)[1:] == [
        "CLM-1001: failed, left for a handler. TimeoutError: no reply",
        "CLM-1001 isn't waiting.",
        "CLM-1002: declined",
    ]
    assert status("CLM-1001") == "needs_handler"


def test_each_claim_is_worked_from_a_clean_start(models, script, decision):
    queue = script(
        ("read_queue", {}), hand_over("CLM-1001"), hand_over("CLM-1002"), "Done."
    )
    first, second = [
        script(("read_claim", {}), decision("decline", 0), "Declined.")
        for _ in range(2)
    ]
    models(queue, first, second)
    run_queue(2)

    told = "\n".join(message.text for message in queue.seen[-1])
    claims = {claim["claim_id"]: claim for claim in api.get("/api/claims")}
    for claim_id in ("CLM-1001", "CLM-1002"):
        claim = api.get(f"/api/claims/{claim_id}")
        assert claim["summary"] in told
        assert claim["story"] not in told
        assert claims[claim_id]["customer_name"] not in told
        assert all(doc["content"] not in told for doc in claim["documents"])

    assert [m.type for m in second.seen[0]] == ["system", "human"]
    assert "CLM-1001" not in "\n".join(m.text for m in second.seen[-1])


def test_one_claim_at_a_time(models, script, monkeypatch):
    events = []

    def work(claim_id):
        events.append(f"{claim_id} starts")
        time.sleep(0.05)
        events.append(f"{claim_id} ends")
        return f"{claim_id}: declined"

    monkeypatch.setattr(main, "work", work)
    models(script([hand_over("CLM-1001"), hand_over("CLM-1002")], "Done."))
    run_queue(2)
    assert events == [
        "CLM-1001 starts",
        "CLM-1001 ends",
        "CLM-1002 starts",
        "CLM-1002 ends",
    ]


def test_a_to_do_list_that_is_refused_is_explained(models, script):
    item = {"content": "", "status": "to_do"}
    queue = script(("write_todos", {"todos": [item]}), "Done.")
    models(queue)
    run_queue(1)
    assert "at least 1 character" in tool_results(queue)[0]

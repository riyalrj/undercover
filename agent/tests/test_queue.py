"""One run over the queue, with a stub for the queue agent and one for each claim."""

import time

import pytest

from agent import api, main
from agent.queue import recover, run_queue, waiting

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
    models(script([hand_over("CLM-1001"), hand_over("CLM-1002")], "Done.", "Done."))
    run_queue(2)
    assert events == [
        "CLM-1001 starts",
        "CLM-1001 ends",
        "CLM-1002 starts",
        "CLM-1002 ends",
    ]


def test_a_to_do_list_that_is_refused_is_explained(models, script):
    item = {"content": "", "status": "to_do"}
    queue = script(("write_todos", {"todos": [item]}), "Done.", "Done.")
    models(queue)
    run_queue(1)
    assert "at least 1 character" in tool_results(queue)[0]


def reminders(llm):
    """Return what the finishing check told the agent."""
    return [m.text for m in llm.seen[-1] if m.type == "human"][1:]


def test_a_missed_claim_is_worked_before_the_end(models, script, declined):
    queue = script(
        hand_over("CLM-1001"),
        hand_over("CLM-1002"),
        "Worked two claims.",
        hand_over("CLM-1003"),
        "Worked three claims.",
    )
    models(queue, declined(), declined(), declined())
    assert run_queue(3) == "Worked three claims."
    [reminder] = reminders(queue)
    assert reminder.startswith("These claims are still waiting: CLM-1003.")
    assert status("CLM-1003") == "decided"


def test_claims_beyond_the_cap_are_not_missed(models, script, declined):
    queue = script(hand_over("CLM-1004"), hand_over("CLM-1002"), "Worked two claims.")
    models(queue, declined(), declined())
    assert run_queue(2) == "Worked two claims."
    assert reminders(queue) == []
    assert len(waiting()) == 23


def test_a_failed_claim_not_tried_again_is_missed(models, script, declined, failing):
    queue = script(
        hand_over("CLM-1002"),
        "It failed.",
        hand_over("CLM-1002"),
        "Worked one claim.",
    )
    models(queue, failing(), declined())
    assert run_queue(1) == "Worked one claim."
    assert "still waiting: CLM-1002 (failed once)." in reminders(queue)[0]
    assert status("CLM-1002") == "decided"


def test_a_missed_claim_that_then_fails_is_missed_again(
    models, script, declined, failing
):
    queue = script(
        "Done.",
        hand_over("CLM-1001"),
        "It failed.",
        hand_over("CLM-1001"),
        "Worked one claim.",
    )
    models(queue, failing(), declined())
    assert run_queue(1) == "Worked one claim."
    assert len(reminders(queue)) == 2
    assert status("CLM-1001") == "decided"


def test_open_items_are_ticked_off_before_the_end(models, script, declined, todos):
    queue = script(
        todos(CLM_1001="in_progress"),
        hand_over("CLM-1001"),
        "Worked one claim.",
        todos(CLM_1001="done"),
        "Worked one claim. It was declined.",
    )
    models(queue, declined())
    assert run_queue(1) == "Worked one claim. It was declined."
    assert "open items: CLM-1001." in reminders(queue)[0]
    [item] = api.get("/api/runs/latest")["todos"]
    assert item["status"] == "done"


def test_an_agent_that_ignores_the_reminder_can_finish(models, script, declined):
    queue = script(hand_over("CLM-1001"), "Done.", "I said done.", "Not reached.")
    models(queue, declined())
    assert run_queue(2) == "I said done."
    assert len(reminders(queue)) == 1
    assert status("CLM-1002") == "waiting"


def test_no_summary(models, script, declined):
    models(script(hand_over("CLM-1001"), ""), declined())
    assert run_queue(1) == "The agent didn't write a summary."


def test_a_provider_that_goes_down_ends_the_run(models, script, declined):
    models(script(hand_over("CLM-1001"), *[SLOW] * 5), declined())
    summary = "The run stopped early. TimeoutError: no reply"
    assert run_queue(3) == summary
    run = api.get("/api/runs/latest")
    assert run["summary"] == summary
    assert run["finished_at"]
    statuses = [claim["status"] for claim in api.get("/api/claims")]
    assert (statuses.count("decided"), statuses.count("waiting")) == (1, 24)


def test_a_run_stopped_by_hand_is_closed(models, script, monkeypatch):
    def stop(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(main, "work", stop)
    models(script(hand_over("CLM-1001")))
    with pytest.raises(KeyboardInterrupt):
        run_queue(1)
    run = api.get("/api/runs/latest")
    assert run["summary"] == "The run was stopped before it finished."


def left_behind(claim_id):
    """Leave a claim in progress, as a run that died would."""
    api.post(f"/api/claims/{claim_id}/start", {"thread_id": "a run that died"})


def test_recovering_every_claim_left_behind():
    for claim_id in ("CLM-1001", "CLM-1002"):
        left_behind(claim_id)
    recover(None)
    assert status("CLM-1001") == status("CLM-1002") == "waiting"
    left_behind("CLM-1001")
    recover(None)
    assert status("CLM-1001") == "needs_handler"
    [*_, last] = api.get("/api/claims/CLM-1001/steps")
    assert last["detail"] == "An earlier run stopped partway."


def test_recovering_one_claim():
    for claim_id in ("CLM-1001", "CLM-1002"):
        left_behind(claim_id)
    recover("CLM-1001")
    assert status("CLM-1001") == "waiting"
    assert status("CLM-1002") == "in_progress"

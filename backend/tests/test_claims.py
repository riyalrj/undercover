from concurrent.futures import ThreadPoolExecutor
from itertools import count

import pytest
from sqlalchemy import update

from backend import claims
from backend.database import connect, records, transaction
from backend.records import get_claim

URL = "/api/claims/CLM-1008"


def start(client):
    response = client.post(f"{URL}/start", json={"thread_id": "thread-1"})
    assert response.status_code == 200
    return response.json()


def decide(client, decision, payout):
    return client.post(
        f"{URL}/decision",
        json={
            "reason": "The wording covers this.",
            "policy_section": "2. Trip Cancellation and Interruption",
            "decision": decision,
            "payout": payout,
        },
    )


def pay(client, amount):
    return client.post(f"{URL}/payment", json={"amount": amount})


def sign_off(client, handler_id="HND-01"):
    return client.post(f"{URL}/sign-off", json={"handler_id": handler_id})


def fail(client, reason="TimeoutError: no reply"):
    return client.post(f"{URL}/failure", json={"reason": reason})


def add_steps(client, *titles):
    steps = [{"title": title, "detail": "{}"} for title in titles]
    assert client.post(f"{URL}/steps", json={"steps": steps}).status_code == 201


def claim(client):
    return client.get(URL).json()


def assert_refused(response, words):
    assert response.status_code == 409
    assert words in response.json()["detail"]


def test_start(client):
    started = start(client)
    assert started["status"] == "in_progress"
    assert started["thread_id"] == "thread-1"


def test_start_only_once(client):
    start(client)
    response = client.post(f"{URL}/start", json={"thread_id": "thread-2"})
    assert_refused(response, "already in progress")
    assert claim(client)["thread_id"] == "thread-1"


def test_steps_are_kept_in_order(client):
    start(client)
    add_steps(client, "Read the claim", "Read the policy")
    add_steps(client)
    add_steps(client, "Record the decision")
    steps = client.get(f"{URL}/steps").json()
    assert [s["title"] for s in steps] == [
        "Read the claim",
        "Read the policy",
        "Record the decision",
    ]


def test_a_failed_claim_is_tried_again_then_left_for_a_handler(client):
    start(client)
    add_steps(client, "First try")
    failed = fail(client).json()
    assert (failed["status"], failed["failures"]) == ("waiting", 1)
    assert start(client)["status"] == "in_progress"
    add_steps(client, "Second try")
    failed = fail(client, "It finished without a decision.").json()
    assert (failed["status"], failed["failures"]) == ("needs_handler", 2)
    assert failed["outcome"] is None
    steps = client.get(f"{URL}/steps").json()
    assert [(s["title"], s["detail"]) for s in steps] == [
        ("First try", "{}"),
        ("Couldn't finish, so back in the queue", "TimeoutError: no reply"),
        ("Trying again", ""),
        ("Second try", "{}"),
        ("Couldn't finish, so left for a handler", "It finished without a decision."),
    ]
    assert start(client)["status"] == "in_progress"


def test_only_a_claim_in_progress_can_fail(client):
    assert_refused(fail(client), "in progress")
    start(client)
    decide(client, "approve", 420)
    assert_refused(fail(client), "no decision")
    pay(client, 420)
    assert_refused(fail(client), "no decision")
    assert claim(client)["status"] == "decided"
    assert claim(client)["failures"] == 0


def test_decide_needs_a_started_claim(client):
    assert_refused(decide(client, "decline", 0), "in progress")
    assert claim(client)["status"] == "waiting"


def start_again(client):
    return client.post(f"{URL}/start", json={"thread_id": "thread-2"})


def test_decide_only_once(client):
    start(client)
    first = decide(client, "approve", 420).json()
    assert decide(client, "approve", 420).json() == first
    for other in (("approve", 900), ("decline", 0)):
        assert_refused(decide(client, *other), "a different decision")
    assert claim(client) == first
    assert_refused(start_again(client), "already in progress")
    paid = pay(client, 420).json()
    assert decide(client, "approve", 420).json() == paid
    assert_refused(start_again(client), "already been decided")


def test_a_repeated_decision_still_waits_for_a_sign_off(client):
    start(client)
    first = decide(client, "approve", 2240).json()
    assert decide(client, "approve", 2240).json() == first
    assert first["status"] == "awaiting_sign_off"
    assert_refused(start_again(client), "already been decided")


@pytest.mark.parametrize(
    ("decision", "payout"),
    [("approve", 0), ("decline", 50), ("refer", 50), ("approve", -5), ("maybe", 0)],
)
def test_payout_must_match_the_decision(client, decision, payout):
    start(client)
    assert decide(client, decision, payout).status_code == 422
    assert claim(client)["status"] == "in_progress"


@pytest.fixture
def clock(monkeypatch):
    """Give every change a time of its own."""
    ticks = count(1)
    monkeypatch.setattr(claims, "now", lambda: f"moment {next(ticks)}")


@pytest.mark.usefixtures("clock")
def test_a_small_approval_is_in_progress_until_it_is_paid(client):
    start(client)
    approved = decide(client, "approve", 420).json()
    assert approved["status"] == "in_progress"
    assert approved["payment"] is None
    assert_refused(pay(client, 400), "must be the approved payout, $420.00")
    paid = pay(client, 420).json()
    assert paid["status"] == "decided"
    assert paid["payment"]["amount"] == 420

    assert pay(client, 420).json() == paid
    assert_refused(pay(client, 400), "must be the approved payout, $420.00")
    assert claim(client) == paid


@pytest.mark.parametrize("decision", ["decline", "refer"])
def test_only_approvals_are_paid(client, decision):
    start(client)
    assert decide(client, decision, 0).json()["status"] == "decided"
    assert_refused(pay(client, 100), "Only an approved claim")
    assert_refused(pay(client, 0), "Only an approved claim")


def test_undecided_claim_is_not_paid(client):
    start(client)
    assert_refused(pay(client, 100), "Only an approved claim")


@pytest.mark.parametrize(
    ("payout", "status"), [(1000.00, "in_progress"), (1000.01, "awaiting_sign_off")]
)
def test_the_limit(client, payout, status):
    start(client)
    assert decide(client, "approve", payout).json()["status"] == status


def test_large_payout_is_blocked_until_sign_off(client):
    start(client)
    assert decide(client, "approve", 2240).json()["status"] == "awaiting_sign_off"
    for amount in (2240, 900):
        assert_refused(pay(client, amount), "Payment blocked")
    assert claim(client)["payment"] is None

    signed = sign_off(client).json()
    assert signed["status"] == "in_progress"
    assert signed["sign_off"]["handler_name"] == "Dana Whitfield"
    assert signed["sign_off"]["signed_off_at"]
    assert signed["payment"] is None
    assert_refused(pay(client, 900), "must be the approved payout, $2,240.00")

    paid = pay(client, 2240).json()
    assert paid["status"] == "decided"
    assert paid["sign_off"] == signed["sign_off"]
    assert paid["payment"]["amount"] == 2240
    assert pay(client, 2240).json() == paid


def test_the_agent_is_told_once_the_sign_off_is_saved(client, agent):
    def look():
        with connect() as db:
            return get_claim(db, "CLM-1008").model_dump()

    agent.look = look
    start(client)
    decide(client, "approve", 2240)
    signed = sign_off(client).json()
    asked = [("POST", "http://agent/claims/CLM-1008/resume", signed)]
    assert agent.asked == asked
    assert_refused(sign_off(client), "isn't waiting")
    assert agent.asked == asked


def test_a_sign_off_stands_when_the_agent_cannot_be_reached(client, agent, caplog):
    agent.running = False
    start(client)
    decide(client, "approve", 2240)
    response = sign_off(client)
    assert response.status_code == 200
    assert claim(client) == response.json()
    assert caplog.messages == [
        "CLM-1008 waits for the agent's next run. Nobody is listening."
    ]


def test_sign_off_needs_a_claim_waiting_for_it(client):
    start(client)
    assert_refused(sign_off(client), "isn't waiting")
    decide(client, "approve", 420)
    assert_refused(sign_off(client), "isn't waiting")


def test_sign_off_needs_a_handler_with_authority(client, agent):
    start(client)
    decide(client, "approve", 2240)
    assert sign_off(client, "HND-99").status_code == 404
    trainee = {"name": "Priya Raman", "can_approve_over_limit": False}
    with transaction() as db:
        db.execute(
            update(records).where(records.c.id == "HND-03").values(record=trainee)
        )
    assert_refused(sign_off(client, "HND-03"), "Priya Raman can't sign off")
    assert claim(client)["status"] == "awaiting_sign_off"
    assert claim(client)["payment"] is None
    assert agent.asked == []


@pytest.mark.usefixtures("clock")
def test_payments_at_once_record_one(client):
    start(client)
    decide(client, "approve", 420)
    with ThreadPoolExecutor(8) as pool:
        responses = list(pool.map(lambda _: pay(client, 420), range(8)))
    assert [r.status_code for r in responses] == [200] * 8
    assert len({r.json()["payment"]["paid_at"] for r in responses}) == 1

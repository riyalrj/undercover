"""What the agent records about its own work: the time, the tokens and the cost."""

import pytest
from langchain_core.messages import AIMessage
from sqlalchemy import select

from agent import dispatcher, meter
from agent.tests import dashboard
from backend import database

THREE_DAYS = 3 * 24 * 60 * 60


class Clock:
    """A clock that moves only when a test says so."""

    def __init__(self):
        self.time = 0.0

    def __call__(self):
        return self.time


@pytest.fixture
def clock(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(meter, "monotonic", clock)
    return clock


@pytest.fixture
def slow(clock, script):
    """Make a stub model that takes 5 seconds over each reply."""

    def replies(messages):
        for message in messages:
            clock.time += 5
            yield message

    def make(*messages):
        llm = script(*messages)
        llm.replies = replies(llm.replies)
        return llm

    return make


def priced(call, cost):
    """Make a tool call that comes with what OpenRouter says it used."""
    name, args = call
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": f"{name} {cost}"}],
        response_metadata={
            "token_usage": {"prompt_tokens": 900, "completion_tokens": 50, "cost": cost}
        },
    )


def recorded(claim_id="CLM-1001"):
    """Return each stretch of work on a claim as its seconds, tokens and cost."""
    work = database.work.c
    columns = (work.seconds, work.input_tokens, work.output_tokens, work.cost)
    with database.connect() as db:
        rows = db.execute(select(*columns).where(work.claim_id == claim_id))
        return [tuple(row) for row in rows]


def test_each_model_call_is_recorded(work, slow, decision):
    work(slow(priced(("read_claim", {}), 0.002), priced(decision("refer", 0), 0.003)))
    assert recorded() == [(5, 900, 50, 0.002), (5, 900, 50, 0.003), (0, 0, 0, 0)]


def test_a_reply_without_a_cost_is_free(work, slow, decision):
    work(slow(priced(("read_claim", {}), None), decision("decline", 0)))
    assert recorded() == [(5, 900, 50, 0), (5, 0, 0, 0), (0, 0, 0, 0)]


def test_both_tries_are_counted(work, slow, decision):
    work(slow(priced(("read_claim", {}), 0.002), "I'm not sure."))
    work(slow(priced(decision("decline", 0), 0.003)))
    assert sum(cost for *_, cost in recorded()) == pytest.approx(0.005)
    assert sum(seconds for seconds, *_ in recorded()) == 15


@pytest.mark.usefixtures("running_service")
def test_the_wait_for_a_sign_off_is_left_out(work, slow, decision, clock, models):
    work(slow(("read_claim", {}), decision("approve", 2240)), "CLM-1008")
    clock.time += THREE_DAYS
    models(slow())
    dashboard.post("/api/claims/CLM-1008/sign-off", {})
    assert dashboard.get("/api/claims/CLM-1008")["payment"]
    assert sum(seconds for seconds, *_ in recorded("CLM-1008")) == 10


def test_a_claim_that_is_killed_keeps_what_it_had_recorded(work, script):
    at_the_end = []

    def until_killed(messages):
        yield from messages
        at_the_end.extend(recorded())
        raise KeyboardInterrupt

    llm = script(priced(("read_claim", {}), 0.002), priced(("read_policy", {}), 0.004))
    llm.replies = until_killed(llm.replies)
    with pytest.raises(KeyboardInterrupt):
        work(llm)
    assert [cost for *_, cost in at_the_end] == [0.002, 0.004]


def test_claims_worked_at_once_keep_their_own_costs(team, only, script, decision):
    costs = {"CLM-1001": 0.001, "CLM-1002": 0.002, "CLM-1003": 0.004}
    only(*costs)
    team(
        {
            claim_id: script(
                priced(("read_claim", {}), cost), priced(decision("decline", 0), cost)
            )
            for claim_id, cost in costs.items()
        }
    )
    dispatcher.dispatch(3)
    claims = dashboard.get("/api/dispatches/latest")["claims"]
    assert {claim["claim_id"]: claim["cost"] for claim in claims} == {
        claim_id: 2 * cost for claim_id, cost in costs.items()
    }


def test_a_claim_worked_by_name_has_no_run(work, script, decision):
    work(script(priced(decision("decline", 0), 0.002)))
    with database.connect() as db:
        runs = db.execute(select(database.work.c.run_id)).scalars()
        assert list(runs) == [None, None]

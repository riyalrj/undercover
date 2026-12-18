import sys

import pytest

from agent import __main__ as command
from agent import main


@pytest.fixture
def work(monkeypatch, capsys):
    """Run the command with a stub model for each claim and return what it prints."""

    def run(models, *arguments):
        monkeypatch.setattr(main, "model", lambda: next(models))
        monkeypatch.setattr(sys, "argv", ["agent", *arguments])
        command.main()
        return capsys.readouterr().out.splitlines()

    return run


def test_one_claim(work, script, decision):
    llm = script(decision("approve", 420), ("pay_claim", {"amount": 420}), "Paid.")
    assert work(iter([llm]), "CLM-1001") == ["CLM-1001: approved $420.00, paid"]
    assert len(command.waiting()) == 24


def test_the_queue_in_order(work, script, decision):
    work(iter([script(decision("decline", 0), "Declined.")]), "CLM-1002")
    models = iter(
        [
            script(decision("approve", 420), ("pay_claim", {"amount": 420}), "Paid."),
            script(decision("approve", 2240), "Waiting."),
            *[script(decision("refer", 0), "Referred.") for _ in range(22)],
        ]
    )
    lines = work(models)
    assert lines[:3] == [
        "CLM-1001: approved $420.00, paid",
        "CLM-1003: approved $2,240.00, waiting for sign-off",
        "CLM-1004: referred",
    ]
    assert len(lines) == 24
    assert command.waiting() == []


def test_a_failed_claim_can_be_repeated_by_name(work, script, decision):
    models = iter(
        [
            script("I'm not sure."),
            script("Still not sure."),
            script(decision("decline", 0), "Declined."),
        ]
    )
    assert [work(models, "CLM-1005") for _ in range(3)] == [
        ["CLM-1005: failed, back in the queue. It finished without a decision."],
        ["CLM-1005: failed, left for a handler. It finished without a decision."],
        ["CLM-1005: declined"],
    ]


def test_a_refusal_is_explained(work, script, decision):
    work(iter([script(decision("decline", 0), "Declined.")]), "CLM-1001")
    with pytest.raises(SystemExit, match="already been decided"):
        work(iter([]), "CLM-1001")
    with pytest.raises(SystemExit, match="There is no claim CLM-9999"):
        work(iter([]), "CLM-9999")

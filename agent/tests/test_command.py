import sys

import pytest

from agent import __main__ as command
from agent import api
from agent.queue import waiting


@pytest.fixture
def run(monkeypatch, capsys):
    """Run the command and return the lines it prints."""

    def command_line(*arguments):
        monkeypatch.setattr(sys, "argv", ["agent", *arguments])
        command.main()
        return capsys.readouterr().out.splitlines()

    return command_line


def test_one_claim(run, models, script, decision):
    models(script(decision("approve", 420), ("pay_claim", {"amount": 420}), "Paid."))
    assert run("CLM-1001") == ["CLM-1001: approved $420.00, paid"]
    assert len(waiting()) == 24


def test_a_failed_claim_can_be_repeated_by_name(run, models, script, decision):
    models(
        script("I'm not sure."),
        script("Still not sure."),
        script(decision("decline", 0), "Declined."),
    )
    assert [run("CLM-1005") for _ in range(3)] == [
        ["CLM-1005: failed, back in the queue. It finished without a decision."],
        ["CLM-1005: failed, left for a handler. It finished without a decision."],
        ["CLM-1005: declined"],
    ]


def test_the_queue_with_a_cap(run, models, script, decision):
    models(
        script(
            *[("work_claim", {"claim_id": f"CLM-100{n}"}) for n in (1, 2, 3)],
            "Worked two claims.",
        ),
        script(decision("approve", 2240), "Waiting."),
        script(decision("refer", 0), "Referred."),
    )
    assert run("--max-claims", "2") == [
        "CLM-1001: approved $2,240.00, waiting for sign-off",
        "CLM-1002: referred",
        "Worked two claims.",
    ]
    assert len(waiting()) == 23


def test_the_whole_queue(run, models, script, decision):
    claims = [claim["claim_id"] for claim in waiting()]
    models(
        script(*[("work_claim", {"claim_id": each}) for each in claims], "All done."),
        *[script(decision("decline", 0), "Declined.") for _ in claims],
    )
    lines = run()
    assert len(lines) == 26
    assert lines[-1] == "All done."
    assert run() == ["No claims are waiting."]


def test_a_refusal_is_explained(run, models, script, decision):
    models(script(decision("decline", 0), "Declined."))
    run("CLM-1001")
    with pytest.raises(SystemExit, match="already been decided"):
        run("CLM-1001")
    with pytest.raises(SystemExit, match="There is no claim CLM-9999"):
        run("CLM-9999")


def test_a_claim_and_a_cap_do_not_go_together(run):
    with pytest.raises(SystemExit):
        run("CLM-1001", "--max-claims", "2")


def test_a_claim_left_by_a_run_that_died(run, models, script, decision):
    api.post("/api/claims/CLM-1004/start", {"thread_id": "a run that died"})
    models(script(decision("decline", 0), "Declined."))
    assert run("CLM-1004") == [
        "CLM-1004: failed, back in the queue. An earlier run stopped partway.",
        "CLM-1004: declined",
    ]

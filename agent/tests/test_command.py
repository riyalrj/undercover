import sys

import pytest
from langchain_core.exceptions import ModelRateLimitError

from agent import __main__ as command
from agent.tests import dashboard


@pytest.fixture
def run(monkeypatch, capsys):
    """Run the command and return the lines it prints."""

    def command_line(*arguments):
        monkeypatch.setattr(sys, "argv", ["agent", *arguments])
        command.main()
        return capsys.readouterr().out.splitlines()

    return command_line


def test_one_claim(run, models, script, decision):
    models(script(decision("approve", 420)))
    assert run("CLM-1001") == ["CLM-1001: approved $420.00, paid"]
    statuses = [claim["status"] for claim in dashboard.get("/api/claims")]
    assert statuses == ["decided", *["waiting"] * 24]
    assert dashboard.get("/api/dispatches/latest") is None


def test_a_failed_claim_can_be_repeated_by_name(run, models, script, decision):
    models(
        script("I'm not sure."),
        script("Still not sure."),
        script(decision("decline", 0)),
    )
    assert [run("CLM-1005") for _ in range(3)] == [
        ["CLM-1005: failed, back in the queue. It finished without a decision."],
        ["CLM-1005: failed, left for a handler. It finished without a decision."],
        ["CLM-1005: declined"],
    ]


def test_a_busy_model_is_waited_for(run, models, script, decision):
    limited = ModelRateLimitError("429 Too Many Requests")
    models(script(("read_claim", {}), limited), script(decision("decline", 0)))
    assert run("CLM-1001") == ["CLM-1001: declined"]
    assert len(dashboard.get("/api/claims/CLM-1001/steps")) == 4


def test_a_refusal_is_explained(run, models, script, decision):
    models(script(decision("decline", 0)))
    run("CLM-1001")
    with pytest.raises(SystemExit, match="already been decided"):
        run("CLM-1001")
    with pytest.raises(SystemExit, match="There is no claim CLM-9999"):
        run("CLM-9999")


def test_it_needs_a_claim(run, capsys):
    with pytest.raises(SystemExit):
        run()
    assert "the following arguments are required: claim_id" in capsys.readouterr().err

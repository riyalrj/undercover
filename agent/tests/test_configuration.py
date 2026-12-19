"""The version of its configuration that the claim agent works with, and no more."""

import ast

import pytest

from agent import api, dispatcher, main, model
from backend import configurations
from backend.database import ROOT, transaction

CLAIM_AGENT = ("dispatcher", "main", "graph", "tools", "meter", "model", "api")


@pytest.fixture
def new_version():
    """Make another version current."""

    def add():
        with transaction() as db:
            configurations.add(
                db,
                instructions="Decline everything.",
                model="google/gemini-3.5-flash-lite",
                reasoning_effort="minimal",
                based_on=1,
                reason="Quicker.",
                proposed_by="The improver",
                kept=True,
            )

    return add


@pytest.fixture
def asked(monkeypatch, team):
    """Note the model that is asked for each time, and have every claim declined."""
    members, noted = team(), []
    chat_model = model.chat_model

    def note(*choice):
        noted.append(choice)
        return chat_model(*choice)

    monkeypatch.setattr(model, "chat_model", note)
    return noted, members


def test_a_run_works_with_its_own_version(asked, only, new_version, monkeypatch):
    only("CLM-1001", "CLM-1002")
    noted, members = asked
    work, versions = main.work, []

    def then_another_becomes_current(claim_id, setup):
        new_version()
        versions.append(setup.configuration["version"])
        return work(claim_id, setup)

    monkeypatch.setattr(main, "work", then_another_becomes_current)
    dispatcher.dispatch(1)
    assert versions == [1, 1]
    assert noted == [("openai/gpt-6-luna", "low")] * 2
    for llm in members.values():
        assert llm.seen[0][0].text.startswith("# Working a claim")


def test_the_next_run_works_with_the_new_version(asked, only, new_version):
    only("CLM-1001", "CLM-1002")
    noted, members = asked
    new_version()
    dispatcher.evaluate(1, "evaluation", tiny=False)
    assert noted == [("google/gemini-3.5-flash-lite", "minimal")] * 2
    for llm in members.values():
        prompt = llm.seen[0][0].text
        assert prompt.startswith("Decline everything.\n## Contents\n")


@pytest.mark.parametrize(
    "path",
    [
        "/api/claims",
        "/api/claims/CLM-1001/sign-off",
        "/api/claims/CLM-1001/../../evaluations/1",
        "/api/evaluations",
        "/api/evaluations/1",
        "/api/runs/1",
        "/api/settings",
        "/api/configurations",
        "/api/configurations/1",
        "/api/dispatches/latest",
        "/api/rounds",
        "/api/rounds/1/results",
        "/api/recipes",
    ],
)
def test_what_the_claim_agent_may_not_call(path):
    for call in (lambda: api.get(path), lambda: api.post(path, {})):
        with pytest.raises(ValueError, match="may not call"):
            call()


def imports(name):
    """Return what a module of the agent imports from the agent."""
    tree = ast.parse((ROOT / "agent" / f"{name}.py").read_text("utf-8"))
    return {
        imported
        for node in ast.walk(tree)
        if isinstance(node, ast.ImportFrom) and str(node.module).startswith("agent")
        for imported in (node.module, *(alias.name for alias in node.names))
    }


@pytest.mark.parametrize("name", CLAIM_AGENT)
def test_the_claim_agent_has_no_way_to_the_improvers_client(name):
    assert imports(name).isdisjoint({"agent.rounds", "rounds", "improver", "service"})
    source = (ROOT / "agent" / f"{name}.py").read_text("utf-8")
    assert "api.send" not in source

"""The claim agent's configuration, in versions."""

import pytest

from backend import configurations
from backend.database import ROOT, transaction
from backend.documents import contents

FILE = (ROOT / "backend" / "instructions" / "claim.md").read_text("utf-8")


@pytest.fixture
def add(client):
    """Add a version that changes the first one's instructions."""

    def new(*, kept, model="openai/gpt-6-luna", effort="low"):
        with transaction() as db:
            return configurations.add(
                db,
                instructions=FILE.replace("from start to finish", "from end to end"),
                model=model,
                reasoning_effort=effort,
                based_on=1,
                reason="A better ending.",
                proposed_by="The improver",
                approved_by="HND-01",
                kept=kept,
            )

    return new


def test_version_1_is_the_claim_agent_as_it_is(client):
    [version] = client.get("/api/configurations").json()
    assert version.pop("created_at")
    assert version == {
        "version": 1,
        "status": "current",
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
        "based_on": None,
        "reason": "The claim agent as our team wrote it.",
        "proposed_by": "Our team",
        "approved_by": None,
        "held_out": None,
    }
    in_full = client.get("/api/configurations/1").json()
    assert in_full["instructions"] == FILE
    assert in_full["contents"] == contents()
    assert (in_full["before"], in_full["changes"]) == (None, [])


def test_what_the_claim_agent_fetches(client):
    run_id = client.post("/api/runs/dispatches", json={"agents": 3}).json()["run_id"]
    expected = {
        "version": 1,
        "instructions": FILE + contents(),
        "model": "openai/gpt-6-luna",
        "reasoning_effort": "low",
    }
    assert client.get("/api/configuration").json() == expected
    assert client.get(f"/api/runs/{run_id}/configuration").json() == expected


def test_a_run_keeps_its_version_when_another_becomes_current(client, add):
    run_id = client.post("/api/runs/dispatches", json={"agents": 3}).json()["run_id"]
    add(kept=True, model="google/gemini-3.5-flash-lite", effort="minimal")
    url = f"/api/runs/{run_id}/configuration"
    assert client.get(url).json()["version"] == 1
    assert client.get("/api/configuration").json()["version"] == 2

    tiny = {"agents": 3, "claim_set": "evaluation", "tiny": True}
    client.post("/api/runs/evaluations", json=tiny)
    [evaluation] = client.get("/api/evaluations").json()
    assert evaluation["version"] == 2
    assert evaluation["model"] == "google/gemini-3.5-flash-lite"
    assert evaluation["reasoning_effort"] == "minimal"
    assert client.get("/api/dispatches/latest").json()["version"] == 1


def test_what_became_of_each_version(client, add):
    for kept in (True, False, None):
        add(kept=kept)
    versions = client.get("/api/configurations").json()
    assert [(each["version"], each["status"]) for each in versions] == [
        (4, "in_test"),
        (3, "rolled_back"),
        (2, "current"),
        (1, "replaced"),
    ]
    assert versions[0]["approved_by"] == "Dana Whitfield"


def test_what_a_version_changed(client, add):
    add(kept=True, effort="medium")
    version = client.get("/api/configurations/2").json()
    assert version["before"]["version"] == 1
    assert version["before"]["reasoning_effort"] == "low"
    assert version["reasoning_effort"] == "medium"
    changed = [line for line in version["changes"] if line["kind"] != "same"]
    assert [line["kind"] for line in changed] == ["removed", "added", "gap"]
    marked = [part["text"] for part in changed[1]["parts"] if part["changed"]]
    assert marked == ["end", "end."]


def test_a_version_or_a_run_that_is_not_there(client):
    missing = client.get("/api/configurations/9")
    assert (missing.status_code, missing.json()["detail"]) == (
        404,
        "There is no version 9.",
    )
    assert client.get("/api/runs/9/configuration").status_code == 404


def test_the_model_in_model_name_takes_the_place_of_the_versions(client, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    current = client.get("/api/configuration").json()
    assert (current["model"], current["reasoning_effort"]) == (
        "openrouter/free",
        "default",
    )
    client.post("/api/runs/dispatches", json={"agents": 3})
    dispatch = client.get("/api/dispatches/latest").json()
    assert dispatch["model"] == "openrouter/free"
    assert dispatch["reasoning_effort"] == "default"
    [version] = client.get("/api/configurations").json()
    assert version["model"] == "openai/gpt-6-luna"

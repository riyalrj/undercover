"""The platform's settings, and what a new approval limit applies to."""

import pytest

CLAIM = "/api/claims/CLM-1008"


@pytest.fixture
def change(client):
    """Change some of the settings, and return the response."""

    def put(headers=None, **changes):
        settings = client.get("/api/settings").json()
        new = {**settings, **changes}
        return client.put("/api/settings", json=new, headers=headers)

    return put


def decide(client, payout):
    client.post(f"{CLAIM}/start", json={"thread_id": "one"})
    body = {
        "reason": "The wording covers this.",
        "policy_section": "2. Trip Cancellation and Interruption",
        "decision": "approve",
        "payout": payout,
    }
    return client.post(f"{CLAIM}/decision", json=body).json()["status"]


def test_the_settings_to_start_with(client):
    settings = client.get("/api/settings").json()
    assert settings.pop("changed_at")
    models = settings.pop("models")
    assert settings == {
        "payout_approval_limit": 1000,
        "objectives": {"accuracy": 0.6, "grade": 1.0},
        "noise": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 0.15,
            "seconds_per_claim": 0.15,
        },
        "tolerance": {
            "accuracy": 0.1,
            "grade": 0.15,
            "cost_per_claim": 1.0,
            "seconds_per_claim": 0.25,
        },
        "round_spending_limit": 0.5,
        "agents": 25,
        "changed_by": None,
        "model_name": None,
    }
    assert [each["model"] for each in models] == [
        "openai/gpt-6-luna",
        "google/gemini-3.5-flash-lite",
        "deepseek/deepseek-v4.1-flash",
    ]
    assert models[0] == {
        "model": "openai/gpt-6-luna",
        "reasoning_efforts": ["none", "low", "medium"],
        "input_price": 0.1,
        "output_price": 0.5,
    }


def test_a_change_records_who_made_it(client, change):
    changed = change(round_spending_limit=0.75, agents=10)
    assert changed.status_code == 200
    settings = client.get("/api/settings").json()
    assert settings == changed.json()
    assert (settings["round_spending_limit"], settings["agents"]) == (0.75, 10)
    assert settings["payout_approval_limit"] == 1000
    assert settings["changed_by"] == "Dana Whitfield"


def test_marcus_cannot_change_them(client, change, as_marcus):
    before = client.get("/api/settings").json()
    refused = change(as_marcus, payout_approval_limit=5000)
    assert refused.status_code == 403
    assert "needs a handler who can sign off" in refused.json()["detail"]
    assert client.get("/api/settings").json() == before


@pytest.mark.parametrize(
    "wrong",
    [
        {"objectives": {"accuracy": 1.01, "grade": 1}},
        {"objectives": {"accuracy": 0.6, "grade": 3.1}},
        {"agents": 26},
        {"payout_approval_limit": -1},
        {"noise": {"accuracy": 0.1}},
    ],
)
def test_settings_that_make_no_sense(client, change, wrong):
    before = client.get("/api/settings").json()
    assert change(**wrong).status_code == 422
    assert client.get("/api/settings").json() == before


def test_a_new_limit_applies_to_the_next_decision(client, change):
    change(payout_approval_limit=500)
    assert decide(client, 800) == "awaiting_sign_off"
    blocked = client.post(f"{CLAIM}/payment", json={"amount": 800})
    assert "over $500.00" in blocked.json()["detail"]


def test_a_lower_limit_leaves_an_earlier_approval_alone(client, change):
    assert decide(client, 800) == "in_progress"
    change(payout_approval_limit=500)
    paid = client.post(f"{CLAIM}/payment", json={"amount": 800})
    assert paid.json()["payment"]["amount"] == 800


def test_a_higher_limit_leaves_a_held_payout_waiting(client, change):
    assert decide(client, 2240) == "awaiting_sign_off"
    change(payout_approval_limit=3000)
    blocked = client.post(f"{CLAIM}/payment", json={"amount": 2240})
    assert blocked.status_code == 409
    assert "over $1,000.00" in blocked.json()["detail"]


def test_with_model_name_set_it_is_the_only_model(client, monkeypatch):
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    settings = client.get("/api/settings").json()
    assert settings["model_name"] == "openrouter/free"
    assert settings["models"] == [
        {
            "model": "openrouter/free",
            "reasoning_efforts": ["default"],
            "input_price": 0,
            "output_price": 0,
        }
    ]

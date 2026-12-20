"""Who the backend lets act. Supabase Auth is a stand-in with a key of its own."""

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from backend.main import app

# The agent's service makes these calls, and has no key of its own until Week 3.
OPEN_UNTIL_WEEK_3 = {
    "start_claim",
    "add_steps",
    "record_work",
    "work_out_payout",
    "decide_claim",
    "fail_claim",
    "pay_claim",
    "record_dispatch",
    "record_evaluation",
    "stop_runs",
    "finish_run",
    "record_round",
    "record_round_evaluation",
    "record_round_work",
    "record_proposal",
    "record_review",
    "record_verdict",
    "finish_round",
}
OPERATIONS = [
    (method, path, operation)
    for path, methods in app.openapi()["paths"].items()
    for method, operation in methods.items()
]
FOR_HANDLERS = [
    pytest.param((method, path), id=operation["operationId"])
    for method, path, operation in OPERATIONS
    if "security" in operation
]
WRONG = {
    "no token": lambda _: {},
    "expired": lambda auth: auth.header(age=2 * 60 * 60),
    "for another audience": lambda auth: auth.header(aud="anon"),
    "signed by another key": lambda auth: auth.header(
        key=ec.generate_private_key(ec.SECP256R1())
    ),
    "signed another way": lambda auth: auth.header(key="s" * 40, algorithm="HS256"),
    "not a token": lambda _: {"Authorization": "Bearer dana"},
}


def test_every_write_needs_a_sign_in_or_is_the_agents():
    unsigned = {
        operation["operationId"]
        for method, _, operation in OPERATIONS
        if method != "get" and "security" not in operation
    }
    assert unsigned == OPEN_UNTIL_WEEK_3


@pytest.mark.parametrize("wrong", WRONG)
@pytest.mark.parametrize("action", FOR_HANDLERS)
def test_an_action_without_a_valid_sign_in(client, auth, agent, action, wrong):
    client.headers.pop("Authorization")
    response = client.request(*action, headers=WRONG[wrong](auth))
    assert response.status_code == 401
    assert "Sign in" in response.json()["detail"]
    assert agent.asked == []


@pytest.mark.parametrize(
    ("email", "name", "senior"),
    [
        ("dana.whitfield@undercover.example", "Dana Whitfield", True),
        ("marcus.oyelaran@undercover.example", "Marcus Oyelaran", False),
        ("priya.raman@undercover.example", "Priya Raman", False),
    ],
)
def test_who_is_signed_in(client, auth, email, name, senior):
    me = client.get("/api/me", headers=auth.header(email)).json()
    assert (me["name"], me["can_approve_over_limit"]) == (name, senior)


def test_a_clock_that_is_a_little_slow(client, auth):
    """Supabase's clock is ahead of ours, so its token is from our future."""
    assert client.get("/api/me", headers=auth.header(age=-10)).status_code == 200
    assert client.get("/api/me", headers=auth.header(age=-60)).status_code == 401


def test_somebody_else_with_an_account(client, auth):
    response = client.get("/api/me", headers=auth.header("someone@example.com"))
    assert response.status_code == 403
    assert response.json()["detail"] == (
        "someone@example.com isn't one of our claims handlers."
    )


def test_the_public_keys_are_out_of_reach(client, monkeypatch):
    def unreachable(_):
        raise jwt.PyJWKClientConnectionError("no route")

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", unreachable)
    response = client.get("/api/me")
    assert response.status_code == 503
    assert "can't be checked just now" in response.json()["detail"]


def test_the_keys_come_from_the_project(client, auth, monkeypatch):
    asked = []

    def fetch(keys):
        asked.append(keys.uri)
        return auth.keys

    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", fetch)
    client.get("/api/me")
    assert asked == ["https://supabase.test/auth/v1/.well-known/jwks.json"]

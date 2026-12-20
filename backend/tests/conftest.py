import json
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from jwt.algorithms import ECAlgorithm

from backend import agent_service, judge, sign_in
from backend.main import app
from backend.seed import seed
from backend.tests.judging import Judge
from backend.tests.playing import Player, keep_few

DANA = "dana.whitfield@undercover.example"


class Auth:
    """Stands in for Supabase Auth, with a signing key of its own."""

    def __init__(self):
        self.key = ec.generate_private_key(ec.SECP256R1())
        public = json.loads(ECAlgorithm.to_jwk(self.key.public_key()))
        self.keys = {"keys": [{**public, "kid": "ours", "alg": "ES256", "use": "sig"}]}

    def token(self, email=DANA, *, age=0, key=None, algorithm="ES256", **changes):
        """Sign a handler in, with a token that Supabase made some seconds ago."""
        made = datetime.now(UTC) - timedelta(seconds=age)
        claims = {
            "aud": "authenticated",
            "email": email,
            "iat": made,
            "exp": made + timedelta(hours=1),
            **changes,
        }
        signer = key or self.key
        return jwt.encode(claims, signer, algorithm, headers={"kid": "ours"})

    def header(self, *args, **changes):
        return {"Authorization": f"Bearer {self.token(*args, **changes)}"}


@pytest.fixture
def auth(monkeypatch):
    """Answer the backend's requests for Supabase's public keys."""
    service = Auth()
    monkeypatch.setenv("VITE_SUPABASE_URL", "https://supabase.test")
    monkeypatch.setattr(jwt.PyJWKClient, "fetch_data", lambda _: service.keys)
    sign_in.public_keys.cache_clear()
    return service


@pytest.fixture(autouse=True)
def no_supabase(monkeypatch):
    """Keep the tests on SQLite, even if the terminal has a DATABASE_URL."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("MODEL_NAME", raising=False)


class AgentService:
    """Stands in for the agent's service, and notes what it is asked to do."""

    def __init__(self):
        self.asked = []
        self.settings = None
        self.running = True
        self.reply = httpx.Response(202)
        self.look = lambda: None

    def answer(self, request):
        if not self.running:
            raise httpx.ConnectError("Nobody is listening.")
        self.asked.append((request.method, str(request.url), self.look()))
        self.settings = json.loads(request.content or "null")
        return self.reply

    def client(self):
        transport = httpx.MockTransport(self.answer)
        return httpx.Client(base_url="http://agent", transport=transport)


@pytest.fixture(autouse=True)
def agent(monkeypatch):
    service = AgentService()
    monkeypatch.setattr(agent_service, "client", service.client)
    return service


@pytest.fixture(autouse=True)
def stub_judge(monkeypatch):
    """Answer the backend's calls to the judge."""
    stub = Judge()
    monkeypatch.setattr(judge, "client", stub.client)
    return stub


@pytest.fixture
def client(tmp_path, monkeypatch, auth):
    """Return a client for the backend, with Dana Whitfield signed in."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    seed()
    return TestClient(app, headers=auth.header())


@pytest.fixture
def as_marcus(auth):
    """Sign a request in as Marcus Oyelaran, who can't sign off over the limit."""
    return auth.header("marcus.oyelaran@undercover.example")


@pytest.fixture
def evaluation(client):
    """Start the record of an evaluation, and return its id."""

    settings = {"agents": 5, "claim_set": "evaluation", "tiny": False}

    def start(**changes):
        response = client.post("/api/runs/evaluations", json={**settings, **changes})
        assert response.status_code == 201
        return response.json()["run_id"]

    return start


@pytest.fixture
def agent_on(client):
    """Play the agent's part on one copy."""

    def work(run_id, claim_id, decision=None, payout=0.0):
        claim_id = f"{claim_id}-E{run_id}"
        url = f"/api/claims/{claim_id}"
        spent = {"run_id": run_id, "seconds": 12, "cost": 0.003}
        tokens = {"input_tokens": 1, "output_tokens": 1}
        client.post(f"{url}/start", json={"thread_id": claim_id})
        client.post(f"{url}/work", json={**spent, **tokens})
        body = {
            "reason": f"Because of {claim_id}.",
            "policy_section": "3. Trip Delay",
            "decision": decision,
            "payout": payout,
        }
        if decision:
            return client.post(f"{url}/decision", json=body)
        return client.post(f"{url}/failure", json={"reason": "No decision."})

    return work


@pytest.fixture
def player(client):
    """Play the agent's service through a round."""
    return Player(client)


@pytest.fixture
def few(client):
    """Keep only the first few claims of each set, as a round works them all."""
    return keep_few

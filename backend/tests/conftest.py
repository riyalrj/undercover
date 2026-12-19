import json
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from jwt.algorithms import ECAlgorithm

from backend import agent_service, sign_in
from backend.main import app
from backend.seed import seed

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

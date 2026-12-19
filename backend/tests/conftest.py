import json

import httpx
import pytest
from fastapi.testclient import TestClient

from backend import agent_service
from backend.main import app
from backend.seed import seed


@pytest.fixture(autouse=True)
def no_supabase(monkeypatch):
    """Keep the tests on SQLite, even if the terminal has a DATABASE_URL."""
    monkeypatch.delenv("DATABASE_URL", raising=False)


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
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    seed()
    return TestClient(app)

import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from agent import api
from backend.main import app
from backend.seed import seed


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    seen: list = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        return super()._generate(messages, *args, **kwargs)


@pytest.fixture(autouse=True)
def backend(tmp_path, monkeypatch):
    """Point the agent at a backend with its own database."""
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    seed()
    monkeypatch.setattr(api, "client", lambda: TestClient(app))


@pytest.fixture
def script():
    """Make a stub model from tool calls, given as (name, args), and messages."""

    def make(*replies):
        messages = [
            AIMessage(content=reply)
            if isinstance(reply, str)
            else AIMessage(
                content="",
                tool_calls=[{"name": reply[0], "args": reply[1], "id": str(number)}],
            )
            for number, reply in enumerate(replies)
        ]
        return StubModel(messages=iter(messages), seen=[])

    return make


@pytest.fixture
def decision():
    """Make a call to record_decision."""

    def make(choice, payout):
        args = {
            "reason": "The wording covers this.",
            "policy_section": "3. Trip Delay",
            "decision": choice,
            "payout": payout,
        }
        return "record_decision", args

    return make

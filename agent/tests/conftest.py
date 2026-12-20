from collections.abc import Callable, Iterator
from contextlib import nullcontext
from threading import Event

import httpx
import pytest
from fastapi.testclient import TestClient
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import delete

from agent import api, improver, main, model, service
from backend import agent_service, database, judge, sign_in
from backend.main import app
from backend.models import Handler
from backend.seed import seed
from backend.tests.judging import Judge

OUTSIDE = (
    "DATABASE_URL",
    "LANGFUSE_PUBLIC_KEY",
    "LANGFUSE_SECRET_KEY",
    "MODEL_NAME",
    "UNDERCOVER_AGENT",
)


class StubModel(BaseChatModel):
    """A chat model that gives scripted replies, or errors, in place of a real one."""

    replies: Iterator[AIMessage | BaseException]
    seen: list = []
    settings: dict = {}

    @property
    def _llm_type(self):
        return "stub"

    def bind_tools(self, tools, **kwargs):
        self.settings.update(kwargs)
        return self

    def _generate(self, messages, *args, **kwargs):
        self.seen.append(messages)
        reply = next(self.replies)
        if isinstance(reply, BaseException):
            raise reply
        return ChatResult(generations=[ChatGeneration(message=reply)])


class Team(BaseChatModel):
    """Gives each claim a stub model of its own, so they can be worked in any order."""

    members: dict[str, StubModel]
    other: Callable[[], StubModel]

    @property
    def _llm_type(self):
        return "stub team"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        claim_id = messages[1].text.removeprefix("Decide claim ").rstrip(".")
        if claim_id not in self.members:
            self.members[claim_id] = self.other()
        return self.members[claim_id]._generate(messages)


@pytest.fixture(autouse=True)
def backend(tmp_path, monkeypatch):
    """Point the agent at a backend with its own database, and don't wait to retry."""
    for name in OUTSIDE:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "test.db"))
    seed()
    monkeypatch.setattr(api, "client", lambda: TestClient(app))
    monkeypatch.setattr(model, "RETRY_DELAY", 0)


@pytest.fixture(autouse=True)
def dana(monkeypatch):
    """Sign Dana Whitfield in for what a handler does. The backend tests the sign-in."""
    handler = Handler(
        handler_id="HND-01",
        name="Dana Whitfield",
        role="Senior Claims Handler",
        can_approve_over_limit=True,
    )
    monkeypatch.setitem(app.dependency_overrides, sign_in.signed_in, lambda: handler)


@pytest.fixture(autouse=True)
def stub_judge(monkeypatch):
    """Answer the backend's calls to the judge."""
    stub = Judge()
    monkeypatch.setattr(judge, "client", stub.client)
    return stub


@pytest.fixture(autouse=True)
def checkpointer(monkeypatch):
    """Save the claims' progress in memory."""
    saver = InMemorySaver()
    monkeypatch.setattr(main, "progress", lambda: saver)
    monkeypatch.setattr(improver, "progress", lambda: saver)
    return saver


@pytest.fixture(autouse=True)
def stop_the_service(monkeypatch):
    """Keep the backend from calling a real service. Nobody answers its sign-offs."""
    nobody = httpx.MockTransport(lambda _: httpx.Response(503))
    monkeypatch.setattr(
        agent_service,
        "client",
        lambda: httpx.Client(base_url="http://agent", transport=nobody),
    )


@pytest.fixture(autouse=True)
def keep_testing(monkeypatch):
    """Fail if the service ends the process, which would look as if the tests passed."""

    def refuse(_):
        raise AssertionError("The service stopped while a run was still going.")

    monkeypatch.setattr(service.os, "_exit", refuse)


@pytest.fixture
def running_service(monkeypatch):
    """Answer the backend's calls with the agent's real service."""
    client = TestClient(service.app)
    # The service stays up between requests, so a request doesn't start or stop it.
    monkeypatch.setattr(agent_service, "client", lambda: nullcontext(client))
    return client


@pytest.fixture
def script():
    """Make a stub model from its replies.

    A reply is a tool call as (name, args), a list of them, text, an error or a
    message that is ready to send.
    """

    def make(*replies):
        messages = [message(*reply) for reply in enumerate(replies)]
        return StubModel(replies=iter(messages), seen=[])

    def message(number, reply):
        if isinstance(reply, BaseException | AIMessage):
            return reply
        if isinstance(reply, str):
            return AIMessage(content=reply)
        calls = [
            {"name": name, "args": args, "id": f"{number}-{place}"}
            for place, (name, args) in enumerate(
                reply if isinstance(reply, list) else [reply]
            )
        ]
        return AIMessage(content="", tool_calls=calls)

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


@pytest.fixture
def models(monkeypatch):
    """Give each claim that is worked the next of these stub models."""

    def use(*llms):
        following = iter(llms)
        monkeypatch.setattr(model, "chat_model", lambda *_: next(following))

    return use


@pytest.fixture
def work(models):
    """Work a claim with a stub model and return the line about it."""

    def run(llm, claim_id="CLM-1001"):
        models(llm)
        return main.work(claim_id, main.current_setup()).line

    return run


@pytest.fixture
def team(monkeypatch, script, decision):
    """Give claims stub models by their ids. The others decline their claim."""

    def use(members=None, other=lambda: script(decision("decline", 0))):
        team = Team(members=dict(members or {}), other=other)
        monkeypatch.setattr(model, "chat_model", lambda *_: team)
        return team.members

    return use


@pytest.fixture
def only():
    """Keep these claims in the queue and no others."""

    def keep(*claim_ids):
        claims = database.claims
        with database.connect() as db:
            db.execute(delete(claims).where(claims.c.claim_id.not_in(claim_ids)))

    return keep


class Blocked:
    """A stub model that waits for the test before it decides."""

    def __init__(self, llm):
        self.llm = llm
        self.started = Event()
        self.carry_on = Event()
        llm.replies = self.wait(llm.replies)

    def wait(self, replies):
        self.started.set()
        self.carry_on.wait(10)
        yield from replies


@pytest.fixture
def blocked(script, decision):
    """Hold up a run until the test lets it carry on."""
    return Blocked(script(decision("decline", 0)))

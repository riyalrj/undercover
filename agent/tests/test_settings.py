"""What the agent takes from its environment: the keys, and where .env is loaded."""

import os
import runpy

import pytest
from langchain_core.callbacks import BaseCallbackHandler

from agent import api, main, model
from agent.queue import run_queue


class Traces(BaseCallbackHandler):
    """Stands in for Langfuse, and notes the session of each trace that starts."""

    def __init__(self):
        self.sessions = []

    def on_chain_start(self, *_, **run):
        if run["parent_run_id"] is None:
            self.sessions.append(run["metadata"]["langfuse_session_id"])


@pytest.fixture
def traces(monkeypatch):
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "test-key")
    handler = Traces()
    monkeypatch.setattr(main, "CallbackHandler", lambda: handler)
    return handler


def test_a_claim_is_one_session(traces, work, script, decision):
    work(script(("read_claim", {}), decision("approve", 420)))
    thread_id = api.get("/api/claims/CLM-1001")["thread_id"]
    assert traces.sessions == [f"CLM-1001 {thread_id}"]


def test_each_claim_in_a_run_has_its_own_session(traces, models, script, decision):
    queue = script(
        ("work_claim", {"claim_id": "CLM-1001"}),
        ("work_claim", {"claim_id": "CLM-1002"}),
        "Worked two claims.",
    )
    models(queue, *[script(decision("decline", 0)) for _ in range(2)])
    run_queue(2)
    assert [session.split()[0] for session in traces.sessions] == [
        "CLM-1001",
        "CLM-1002",
    ]


def test_no_tracing_without_keys():
    assert main.tracing("CLM-1001", "thread-1") == {}


@pytest.mark.filterwarnings("ignore:.*found in sys.modules")
@pytest.mark.parametrize("module", ["main", "graph", "queue", "__main__"])
def test_importing_the_agent_leaves_the_environment_alone(monkeypatch, module):
    def load_dotenv(**_):
        monkeypatch.setenv("DATABASE_URL", "from .env")

    monkeypatch.setattr("dotenv.load_dotenv", load_dotenv)
    before = dict(os.environ)
    runpy.run_module(f"agent.{module}")
    assert dict(os.environ) == before


def test_model_name(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.delenv("MODEL_NAME", raising=False)
    default = model.chat_model.__wrapped__()
    assert default.model_name == "deepseek/deepseek-v4.1-flash"
    assert default.reasoning_effort == "low"
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    chosen = model.chat_model.__wrapped__()
    assert chosen.model_name == "openrouter/free"
    assert chosen.reasoning_effort is None

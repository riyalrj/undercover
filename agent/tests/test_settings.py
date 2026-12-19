"""What the agent takes from its environment: the keys, and where .env is loaded."""

import os
import runpy

import pytest
from langchain_core.callbacks import BaseCallbackHandler

from agent import api, dispatcher, main, model


class Traces(BaseCallbackHandler):
    """Stands in for Langfuse, and notes each trace's session and its tags."""

    def __init__(self):
        self.sessions = {}

    def on_chain_start(self, *_, **run):
        if run["parent_run_id"] is None:
            noted = run["metadata"]
            tags = noted.get("langfuse_tags", [])
            self.sessions[noted["langfuse_session_id"]] = tags


@pytest.fixture
def traces(monkeypatch):
    monkeypatch.setenv("LANGFUSE_SECRET_KEY", "test-key")
    handler = Traces()
    monkeypatch.setattr(main, "CallbackHandler", lambda: handler)
    return handler


def test_a_claim_is_one_session(traces, work, script, decision):
    work(script(("read_claim", {}), decision("approve", 420)))
    thread_id = api.get("/api/claims/CLM-1001")["thread_id"]
    assert traces.sessions == {f"CLM-1001 {thread_id}": []}


def test_each_claim_in_a_dispatch_has_its_own_session(traces, team, only):
    only("CLM-1001", "CLM-1002", "CLM-1003")
    team()
    dispatcher.dispatch(3)
    tag = f"run-{api.get('/api/dispatches/latest')['run_id']}"
    threads = [
        f"{claim_id} {api.get(f'/api/claims/{claim_id}')['thread_id']}"
        for claim_id in ("CLM-1001", "CLM-1002", "CLM-1003")
    ]
    assert traces.sessions == dict.fromkeys(threads, [tag])


def test_no_tracing_without_keys():
    assert main.tracing("CLM-1001", "thread-1", None) == {}


@pytest.mark.filterwarnings("ignore:.*found in sys.modules")
@pytest.mark.parametrize("module", ["main", "graph", "dispatcher", "__main__"])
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
    assert default.model_name == "openai/gpt-6-luna"
    assert default.reasoning_effort == "low"
    assert model.choice() == {"model": "openai/gpt-6-luna", "reasoning_effort": "low"}
    monkeypatch.setenv("MODEL_NAME", "openrouter/free")
    chosen = model.chat_model.__wrapped__()
    assert chosen.model_name == "openrouter/free"
    assert chosen.reasoning_effort is None
    assert model.choice() == {"model": "openrouter/free", "reasoning_effort": "none"}

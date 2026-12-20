"""The agent's service, as the backend uses it: starting runs and paying sign-offs."""

import httpx
import pytest
from fastapi.testclient import TestClient

from agent import api, dispatcher, service
from agent.tests import dashboard


def claim(claim_id="CLM-1008"):
    return dashboard.get(f"/api/claims/{claim_id}")


def titles(claim_id="CLM-1008"):
    return [step["title"] for step in dashboard.get(f"/api/claims/{claim_id}/steps")]


def sign_off(claim_id="CLM-1008"):
    return dashboard.post(f"/api/claims/{claim_id}/sign-off", {})


@pytest.fixture
def held(work, script, decision):
    """A claim that the agent approved for more than the limit."""
    work(script(("read_claim", {}), decision("approve", 2240)), "CLM-1008")
    return claim()


def test_a_sign_off_is_paid(held, running_service, models, script, capsys):
    llm = script()
    models(llm)
    handler = sign_off()["sign_off"]

    paid = claim()
    assert paid["status"] == "decided"
    assert paid["payment"]["amount"] == 2240
    assert paid["sign_off"] == handler
    assert paid["thread_id"] == held["thread_id"]
    assert paid["outcome"] == held["outcome"]
    assert llm.seen == []
    assert capsys.readouterr().out == "CLM-1008: approved $2,240.00, paid\n"
    [*_, last] = dashboard.get("/api/claims/CLM-1008/steps")
    assert last["title"] == "Paid $2,240.00"
    assert last["detail"] == f"After the sign-off by {handler['handler_name']}."


@pytest.mark.usefixtures("held")
def test_asking_twice_pays_once(running_service, models, script):
    models(script(), script())
    sign_off()
    paid = claim()
    assert running_service.post("/claims/CLM-1008/resume").status_code == 202
    assert claim() == paid
    assert titles().count("Paid $2,240.00") == 1


@pytest.mark.usefixtures("held")
def test_only_a_signed_off_claim_is_picked_up(running_service):
    before = claim()
    running_service.post("/claims/CLM-1008/resume")
    assert claim() == before
    running_service.post("/claims/CLM-1001/resume")
    assert claim("CLM-1001")["status"] == "waiting"


def wait():
    """Wait for the run that is going to finish."""
    with service.running.lock:
        pass


def dispatch(agents=2):
    return dashboard.post("/api/dispatches", {"agents": agents})


def latest():
    return dashboard.get("/api/dispatches/latest")


@pytest.mark.usefixtures("running_service")
def test_a_dispatch_is_started_from_the_backend(team, only):
    only("CLM-1001", "CLM-1002", "CLM-1003")
    team()
    dispatch(agents=2)
    wait()
    assert latest()["agents"] == 2
    assert latest()["status"] == "finished"
    assert latest()["summary"]["declined"] == 3


@pytest.mark.usefixtures("running_service")
def test_a_second_start_is_refused(team, only, blocked):
    only("CLM-1001")
    team({"CLM-1001": blocked.llm})
    dispatch()
    blocked.started.wait(10)
    with pytest.raises(api.Refused, match="already working through a dispatch"):
        dispatch()
    blocked.carry_on.set()
    wait()
    assert latest()["status"] == "finished"
    dispatch()
    wait()
    assert latest()["claims"] == []


@pytest.mark.usefixtures("running_service")
def test_a_run_does_nothing_after_it_shows_as_finished(team, only, monkeypatch):
    """Otherwise the next start is refused, although the dashboard offers it."""
    only("CLM-1001")
    team()
    request, paths = api.request, []

    def noted(method, path, *rest):
        paths.append(path)
        return request(method, path, *rest)

    monkeypatch.setattr(api, "request", noted)
    service.start("a dispatch", lambda: dispatcher.dispatch(1))
    wait()
    assert paths[-1].endswith("/finish")


def test_a_start_outside_the_range_is_refused(running_service):
    for agents in (0, 26):
        start = running_service.post("/dispatches", json={"agents": agents})
        assert start.status_code == 422


@pytest.mark.usefixtures("running_service")
def test_a_dispatch_that_breaks_shows_as_stopped(monkeypatch, caplog):
    def broken(_):
        raise ValueError("broken")

    monkeypatch.setattr(dispatcher, "fan_out", broken)
    dispatch()
    wait()
    assert latest()["status"] == "stopped"
    assert caplog.messages == ["The run was stopped by an error."]


def test_a_run_left_open_by_a_crash_is_closed_at_the_start(monkeypatch):
    dashboard.post("/api/runs/dispatches", {"agents": 3})
    assert latest()["status"] == "running"
    request, tries = api.request, []

    def backend_is_slow_to_start(*args):
        tries.append(args)
        if len(tries) < 3:
            raise httpx.ConnectError("Connection refused")
        return request(*args)

    monkeypatch.setattr(api, "request", backend_is_slow_to_start)
    monkeypatch.setattr(service.time, "sleep", lambda _: None)
    with TestClient(service.app):
        assert len(tries) == 3
        assert latest()["status"] == "stopped"

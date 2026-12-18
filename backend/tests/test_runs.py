import pytest

TODOS = [
    {"content": "CLM-1001: flight home canceled", "status": "in_progress"},
    {"content": "CLM-1002: delayed bag", "status": "to_do"},
]


@pytest.fixture
def run(client):
    response = client.post("/api/runs", json={"max_claims": 2})
    assert response.status_code == 201
    return response.json()


def latest(client):
    return client.get("/api/runs/latest").json()


def test_no_run_yet(client):
    assert latest(client) is None


def test_a_run_from_start_to_finish(client, run):
    assert run["max_claims"] == 2
    assert run["todos"] == []
    assert run["summary"] is None
    assert run["finished_at"] is None

    url = f"/api/runs/{run['run_id']}"
    assert client.put(f"{url}/todos", json={"todos": TODOS}).status_code == 200
    assert latest(client)["todos"] == TODOS
    ticked = [
        {**TODOS[0], "status": "done"},
        {**TODOS[1], "status": "left_for_handler"},
    ]
    client.put(f"{url}/todos", json={"todos": ticked})
    client.post(f"{url}/finish", json={"summary": "Worked two claims."})
    finished = latest(client)
    assert finished["todos"] == ticked
    assert finished["summary"] == "Worked two claims."
    assert finished["finished_at"]


def test_the_latest_run_is_shown(client, run):
    newer = client.post("/api/runs", json={"max_claims": 5}).json()
    assert latest(client) == newer
    assert newer["run_id"] > run["run_id"]


def test_what_a_run_refuses(client, run):
    assert client.post("/api/runs", json={"max_claims": 0}).status_code == 422
    url = f"/api/runs/{run['run_id']}/todos"
    unknown = [{"content": "CLM-1001", "status": "finished"}]
    assert client.put(url, json={"todos": unknown}).status_code == 422
    missing = client.put("/api/runs/99/todos", json={"todos": TODOS})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "There is no run 99."

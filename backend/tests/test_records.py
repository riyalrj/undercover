import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Column, Integer, MetaData, Table, insert, select

from backend.database import connect, transaction
from backend.main import app
from backend.seed import seed


def test_queue(client):
    claims = client.get("/api/claims").json()
    assert [c["claim_id"] for c in claims] == [f"CLM-{n}" for n in range(1001, 1026)]
    assert {c["status"] for c in claims} == {"waiting"}
    assert claims[0]["customer_name"] == "Maya Patel"
    assert claims[0]["decision"] is None


def test_claim(client):
    claim = client.get("/api/claims/CLM-1001").json()
    assert claim["story"].startswith("My flight home from Rome")
    assert len(claim["items"]) == 3
    assert len(claim["documents"]) == 4
    assert claim["amount_claimed"] == 420
    assert claim["status"] == "waiting"
    assert claim["outcome"] is None
    assert claim["sign_off"] is None
    assert claim["payment"] is None


def test_policy_with_add_on(client):
    policy = client.get("/api/claims/CLM-1021/policy").json()
    assert policy["plan"]["name"] == "UnderCover Premium"
    assert policy["plan"]["per_item_limit"] == 300
    [add_on] = policy["add_ons"]
    assert add_on["name"] == "Electronics Plus"
    assert add_on["electronics_per_item_limit"] == 1200


def test_policy_without_add_ons(client):
    policy = client.get("/api/claims/CLM-1001/policy").json()
    assert policy["plan"]["name"]
    assert policy["add_ons"] == []


def test_customer_has_history_and_no_contact_details(client):
    customer = client.get("/api/claims/CLM-1002/customer").json()
    assert set(customer) == {"name", "customer_since", "previous_claims"}
    assert len(customer["previous_claims"]) == 2


def test_every_claim_has_its_records(client):
    for claim in client.get("/api/claims").json():
        url = f"/api/claims/{claim['claim_id']}"
        assert client.get(url).status_code == 200
        assert client.get(f"{url}/policy").status_code == 200
        assert client.get(f"{url}/customer").status_code == 200


def test_unknown_claim(client):
    for path in ("", "/policy", "/customer"):
        response = client.get(f"/api/claims/CLM-9999{path}")
        assert response.status_code == 404
        assert response.json()["detail"] == "There is no claim CLM-9999."


def test_handlers(client):
    handlers = client.get("/api/handlers").json()
    assert [h["handler_id"] for h in handlers] == ["HND-01", "HND-02", "HND-03"]


def test_startup_fills_an_empty_database(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "new.db"))
    with TestClient(app) as client:
        assert len(client.get("/api/claims").json()) == 25


def test_seed_can_run_again(client):
    assert seed() == 25
    assert len(client.get("/api/claims").json()) == 25


@pytest.mark.usefixtures("client")
def test_seed_clears_the_agents_saved_progress():
    agents = MetaData()
    progress, version = [
        Table(name, agents, Column("value", Integer))
        for name in ("checkpoints", "checkpoint_migrations")
    ]
    with transaction() as db:
        agents.create_all(db)
        for each in (progress, version):
            db.execute(insert(each).values(value=1))
    seed()
    with connect() as db:
        assert db.execute(select(progress)).all() == []
        assert db.execute(select(version)).all() == [(1,)]

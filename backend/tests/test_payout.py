import json
import runpy
from itertools import product

import pytest
from sqlalchemy import update

from backend.database import ROOT, settings, transaction
from backend.models import NewPayout, Policy
from backend.payout import work_out

BENEFITS = [
    "trip_cancellation",
    "trip_interruption",
    "trip_delay",
    "baggage_delay",
    "baggage",
    "passport",
    "emergency_medical",
]


def line(kind, amount, **more):
    blank = {"description": kind, "quantity": 1, "nights": 0, "hours": 0}
    return {**blank, "kind": kind, "amount": amount, **more}


def payout(client, claim_id, benefit, *lines, paid_by_others=0):
    body = {"benefit": benefit, "lines": lines, "paid_by_others": paid_by_others}
    return client.post(f"/api/claims/{claim_id}/payout", json=body)


def test_worked_example_1(client):
    stolen_bag = [line("item", amount) for amount in (220, 140, 25)]
    assert payout(client, "CLM-1007", "baggage", *stolen_bag).json() == {
        "calculation": [
            {"step": "item, limited to $150.00", "amount": 150},
            {"step": "item", "amount": 140},
            {"step": "item", "amount": 25},
            {"step": "Less the deductible", "amount": -100},
        ],
        "payout": 215,
        "needs_sign_off": False,
    }


def test_worked_example_2(client):
    answer = payout(client, "CLM-1006", "trip_delay", line("expense", 1720)).json()
    assert answer["calculation"][-1] == {
        "step": "Less the amount over the maximum of $1,500",
        "amount": -220,
    }
    assert (answer["payout"], answer["needs_sign_off"]) == (1500, True)


def test_worked_example_3(client):
    laptop = line("electronics", 1450)
    answer = payout(client, "CLM-1009", "baggage", laptop).json()
    assert (answer["payout"], answer["needs_sign_off"]) == (1150, True)


def test_the_approval_limit_comes_from_the_settings(client):
    laptop = line("electronics", 1450)
    with transaction() as db:
        db.execute(update(settings).values(payout_approval_limit=1150))
    assert not payout(client, "CLM-1009", "baggage", laptop).json()["needs_sign_off"]


def test_no_claim_pays_less_than_nothing(client):
    late = line("expense", 100)
    answer = payout(client, "CLM-1001", "trip_delay", late, paid_by_others=250).json()
    assert answer["calculation"][1:] == [
        {"step": "Less what others have paid or refunded", "amount": -250},
        {"step": "Nothing is left to pay", "amount": 150},
    ]
    assert answer["payout"] == 0


@pytest.mark.parametrize(
    "wrong", [{"quantity": 0}, {"nights": -1}, {"amount": -5}, {"kind": "watch"}]
)
def test_lines_that_make_no_sense(client, wrong):
    response = payout(client, "CLM-1007", "baggage", {**line("item", 50), **wrong})
    assert response.status_code == 422


def test_what_a_payout_needs(client):
    assert payout(client, "CLM-1007", "baggage").status_code == 422
    assert payout(client, "CLM-9999", "baggage", line("item", 50)).status_code == 404


def baskets():
    """Return sets of covered lines, from the everyday to the far over the limits."""
    for size in (9.99, 87.5, 640, 12_345.67):
        everything = [
            line("item", size, quantity=2),
            line("electronics", size * 2),
            line("cash", size / 2),
            line("cash", size),
            line("expense", size),
            line("hotel", size * 3, nights=2),
            line("meals_without_receipts", size, hours=30),
        ]
        yield everything
        yield from ([one] for one in everything[:2])


def test_the_same_answers_as_the_lab(client):
    lab = runpy.run_path(str(ROOT / "labs" / "week2day1_payout.py"))
    records = json.loads((ROOT / "data" / "policies.json").read_text("utf-8"))
    raw = {record["policy_id"]: record for record in records}
    claims = [claim["claim_id"] for claim in client.get("/api/claims").json()]
    policies = [client.get(f"/api/claims/{each}/policy").json() for each in claims]
    cases = list(product(policies, BENEFITS, baskets(), (0, 75.5)))
    assert len(cases) > 1000
    for policy, benefit, lines, paid in cases:
        new = NewPayout.model_validate(
            {"benefit": benefit, "lines": lines, "paid_by_others": paid}
        )
        ours = work_out(Policy.model_validate(policy), new, 1000)
        rounded = [lab["Line"](**each.model_dump()) for each in new.lines]
        theirs = lab["work_out_payout"](
            raw[policy["policy_id"]], benefit, rounded, paid
        )
        assert ours.model_dump() == theirs

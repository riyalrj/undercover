"""The agent's tools, made for one claim so that a run can't touch another."""

import json
from typing import Literal

from langchain_core.tools import BaseTool, tool
from pydantic import BaseModel, Field

from agent import api

TITLES = {
    "read_claim": "Read the claim",
    "read_policy": "Read the policy",
    "read_claim_history": "Read the claim history",
    "read_wording": "Read the policy wording",
    "read_manual": "Read the claims manual",
    "work_out_payout": "Work out the payout",
    "record_decision": "Record the decision",
    "pay_claim": "Pay the claim",
}


class Line(BaseModel):
    """One covered item or expense on a claim."""

    description: str = Field(description="What the item or expense is")
    amount: float = Field(
        description="The total claimed for the line in US dollars, before any limits. "
        "For several items, the total for all of them"
    )
    quantity: int = Field(
        description="How many separate items the line holds, such as 3 for three "
        "shirts. A pair or a set is one item. Use 1 for an expense"
    )
    kind: Literal[
        "item", "electronics", "cash", "expense", "hotel", "meals_without_receipts"
    ] = Field(
        description="item: a belonging, or a pair or set that counts as one item. "
        "electronics: only a phone, tablet, laptop, camera or its lens, e-reader or "
        "smartwatch; any other device is an item. "
        "cash: cash that was lost or stolen. "
        "expense: any other cost with a receipt, such as a medical bill, a meal, a "
        "taxi, a fee or a prepaid trip cost. "
        "hotel: a hotel during a trip delay. "
        "meals_without_receipts: meals during a trip delay with no receipts."
    )
    nights: int = Field(description="For a hotel, the number of nights. Otherwise 0")
    hours: float = Field(
        description="For meals without receipts, the length of the delay in hours. "
        "Otherwise 0"
    )


def read_section(document: str, number: int) -> str:
    """Read a section under its heading, or say which sections there are."""
    try:
        section = api.get(f"/api/documents/{document}/sections/{number}")
    except api.Refused as refusal:
        return str(refusal)
    return f"## {section['title']}\n\n{section['text']}"


@tool(parse_docstring=True)
def read_wording(sections: list[int]) -> str:
    """Read sections of the policy wording, which is the contract with the customer.

    Args:
        sections: The numbers of the sections, such as [3, 9, 10].
    """
    return "\n\n".join(read_section("policy_wording", number) for number in sections)


@tool(parse_docstring=True)
def read_manual(sections: list[int]) -> str:
    """Read sections of the claims manual, which covers what the wording leaves open.

    Args:
        sections: The numbers of the sections, such as [2, 5, 9].
    """
    return "\n\n".join(read_section("claims_manual", number) for number in sections)


def reading_tools(url: str) -> list[BaseTool]:
    """Return the tools for reading one claim and the records behind it."""

    @tool
    def read_claim() -> str:
        """Read the customer's story, the items claimed and the documents."""
        return json.dumps(api.get(url))

    @tool
    def read_policy() -> str:
        """Read the customer's policy, with its plan's limits, add-ons and trip."""
        return json.dumps(api.get(f"{url}/policy"))

    @tool
    def read_claim_history() -> str:
        """Read the claims this customer made before."""
        return json.dumps(api.get(f"{url}/customer"))

    return [read_claim, read_policy, read_claim_history]


def claim_tools(claim_id: str) -> list[BaseTool]:
    """Return the tools for working one claim."""
    url = f"/api/claims/{claim_id}"

    @tool(parse_docstring=True)
    def work_out_payout(
        benefit: Literal[
            "trip_cancellation",
            "trip_interruption",
            "trip_delay",
            "baggage_delay",
            "baggage",
            "passport",
            "emergency_medical",
        ],
        lines: list[Line],
        paid_by_others: float,
    ) -> str:
        """Work out the payout on an approved claim with UnderCover's payout rules.

        Args:
            benefit: The benefit the claim is paid under.
            lines: The covered items and expenses, one for each line of the claim, with
                any excluded ones left out.
            paid_by_others: What a carrier, a hotel or another party has paid or
                refunded for the same loss, or 0.
        """
        body = {
            "benefit": benefit,
            "lines": [line.model_dump() for line in lines],
            "paid_by_others": paid_by_others,
        }
        try:
            return json.dumps(api.post(f"{url}/payout", body))
        except api.Refused as refusal:
            return str(refusal)

    @tool(parse_docstring=True)
    def record_decision(
        reason: str,
        policy_section: str,
        decision: Literal["approve", "decline", "refer"],
        payout: float,
    ) -> str:
        """Record the decision on the claim. This can be done only once.

        Args:
            reason: Two or three sentences that explain the decision and the payout.
            policy_section: The deciding section, such as "3. Trip Delay", or
                "Claims manual, 9. Repeat claims" when the manual decided it.
            decision: Approve, decline or refer.
            payout: The payout in US dollars, or 0 to decline or refer.
        """
        body = {
            "reason": reason,
            "policy_section": policy_section,
            "decision": decision,
            "payout": payout,
        }
        try:
            claim = api.post(f"{url}/decision", body)
        except api.Refused as refusal:
            return str(refusal)
        if claim["status"] == "awaiting_sign_off":
            return "Recorded. The payment waits until a handler signs off."
        if decision == "approve":
            return "Recorded. Now pay the claim."
        return "Recorded."

    @tool(parse_docstring=True)
    def pay_claim(amount: float) -> str:
        """Pay the claim, once it is approved.

        Args:
            amount: The approved payout in US dollars.
        """
        try:
            api.post(f"{url}/payment", {"amount": amount})
        except api.Refused as refusal:
            return str(refusal)
        return f"Paid ${amount:,.2f}."

    return [
        *reading_tools(url),
        read_wording,
        read_manual,
        work_out_payout,
        record_decision,
        pay_claim,
    ]

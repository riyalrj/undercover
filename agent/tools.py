"""The agent's tools, made for one claim so that a run can't touch another."""

import json
from typing import Literal

from langchain_core.tools import BaseTool, tool

from agent import api

TITLES = {
    "read_claim": "Read the claim",
    "read_policy": "Read the policy",
    "read_claim_history": "Read the claim history",
    "read_wording": "Read the policy wording",
    "read_manual": "Read the claims manual",
    "record_decision": "Record the decision",
    "pay_claim": "Pay the claim",
}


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


def claim_tools(claim_id: str) -> list[BaseTool]:
    """Return the tools for working one claim."""
    url = f"/api/claims/{claim_id}"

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
        read_claim,
        read_policy,
        read_claim_history,
        read_wording,
        read_manual,
        record_decision,
        pay_claim,
    ]

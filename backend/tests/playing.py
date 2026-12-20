"""Plays the agent's service through a round, by the calls that it makes."""

from sqlalchemy import delete, select

from backend.database import answers, connect

INSTRUCTIONS = "You decide claims.\nRead the whole clause before you decide.\n"
CHANGE = {
    "kind": "change",
    "text": INSTRUCTIONS,
    "model": "openai/gpt-6-luna",
    "reasoning_effort": "medium",
    "reason": "The agent stopped reading too soon.",
}
RECIPE = {
    "kind": "recipe",
    "text": "1. Call read_results.\n2. Improve this recipe.\n",
    "model": None,
    "reasoning_effort": None,
    "reason": "Fewer steps.",
}


def keep_few(evaluation, held_out):
    """Keep only the first few claims of each set."""
    for claim_set, count in (("evaluation", evaluation), ("held_out", held_out)):
        in_set = answers.c.claim_set == claim_set
        first = select(answers.c.claim_id).where(in_set)
        first = first.order_by(answers.c.claim_id).limit(count)
        with connect() as db:
            kept = db.execute(first).scalars().all()
            others = answers.c.claim_id.not_in(kept)
            db.execute(delete(answers).where(in_set, others))


def labels(claim_set):
    """Return the handlers' answers to a set, by claim id."""
    with connect() as db:
        query = select(answers).where(answers.c.claim_set == claim_set)
        rows = db.execute(query.order_by(answers.c.claim_id)).mappings()
        return {row["claim_id"]: dict(row) for row in rows}


def wrongly(answer):
    """Return a decision that the handler didn't make."""
    return ("refer" if answer[0] == "decline" else "decline"), 0


class Player:
    """Does what the agent's service does in a round, with decisions from the test."""

    def __init__(self, client):
        self.client = client

    def post(self, path, body=None, *, refused=False):
        """Call the backend, and return its reply or its reason to refuse."""
        response = self.client.post(f"/api/rounds/{path}", json=body)
        assert response.is_client_error == refused, response.text
        return response.json()["detail"] if refused else response.json()

    def get(self, round_id):
        return self.client.get(f"/api/rounds/{round_id}").json()

    def start(self, **options):
        return self.post("record", {"handler_id": "HND-01"}, **options)

    def versions(self):
        """Return what became of each version, from the first to the last."""
        listed = self.client.get("/api/configurations").json()
        return [version["status"] for version in reversed(listed)]

    def work(self, run_id, claim_id, answer, *, cost=0.002, seconds=20):
        """Work one claim, with the decision and the payout to make."""
        url = f"/api/claims/{claim_id}"
        started = self.client.post(f"{url}/start", json={"thread_id": claim_id})
        if started.is_client_error:
            return started.json()["detail"]
        tokens = {"input_tokens": 10, "output_tokens": 1}
        spent = {"run_id": run_id, "seconds": seconds, "cost": cost, **tokens}
        self.client.post(f"{url}/work", json=spent)
        decision, payout = answer
        body = {
            "reason": f"The agent's reason for {claim_id}.",
            "policy_section": "3. Trip Delay",
            "decision": decision,
            "payout": payout,
        }
        decided = self.client.post(f"{url}/decision", json=body).json()
        if decided["status"] == "in_progress":
            self.client.post(f"{url}/payment", json={"amount": payout})
        return None

    def evaluate(self, run_id, *, wrong=0, **spent):
        """Work a run's claims, the first few of them wrongly, and finish it."""
        copies = self.client.get(f"/api/runs/{run_id}/claims").json()
        with connect() as db:
            labels = {
                row.claim_id: (row.decision, row.payout)
                for row in db.execute(select(answers))
            }
        refusals = []
        for place, copy in enumerate(copies):
            answer = labels[copy["claim_id"].split("-E")[0]]
            answer = wrongly(answer) if place < wrong else answer
            refusals.append(self.work(run_id, copy["claim_id"], answer, **spent))
        self.client.post(f"/api/runs/{run_id}/finish")
        return refusals

    def next_evaluation(self, round_id, **options):
        reply = self.post(f"{round_id}/evaluations", **options)
        return reply if options.get("refused") else reply["run_id"]

    def evaluations(self, round_id, **spent):
        """Work every evaluation that a round still needs, and return their ids."""
        run_ids = []
        while run_id := self.next_evaluation(round_id):
            self.evaluate(run_id, **spent)
            run_ids.append(run_id)
        return run_ids

    def propose(self, round_id, proposal=None, **options):
        return self.post(f"{round_id}/proposal", proposal or CHANGE, **options)

    def review(self, round_id, decision="approve", reason="", number=None, **options):
        """Answer the proposal that is waiting."""
        if number is None:
            number = self.get(round_id)["proposal"]["number"]
        body = {
            "number": number,
            "decision": decision,
            "reason": reason,
            "handler_id": "HND-01",
        }
        return self.post(f"{round_id}/review", body, **options)

    def verdict(self, round_id, **options):
        return self.post(f"{round_id}/verdict", **options)

    def finish(self, round_id, problem=None):
        self.post(f"{round_id}/finish", {"problem": problem})

    def ready(self, **spent):
        """Start a round and take it through its first evaluations, if it needs them."""
        started = self.start()
        if started["stage"] == "first_evaluations":
            self.evaluations(started["round_id"], **spent)
        return started["round_id"]

    def change(self, round_id, proposal=None):
        """Propose a change and approve it."""
        self.propose(round_id, proposal)
        self.review(round_id)

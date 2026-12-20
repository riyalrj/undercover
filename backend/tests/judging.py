"""Stands in for the judge, behind the real client, so that no test calls a model."""

import json

import httpx
from openrouter import OpenRouter

NEVER = "http://127.0.0.1:1"


def reply(probabilities=(0, 0, 1, 0), score=2.0, grounds=0.9, section=0.8):
    """Build the judge's answer. The probabilities are for F, C, B and A."""
    levels = {str(level): share for level, share in enumerate(probabilities)}
    answers = {
        "grade": {"type": "score", "score": score, "probabilities": levels},
        "same_grounds": {"type": "noul", "noul": grounds},
        "same_section": {"type": "noul", "noul": section},
    }
    usage = {"input_tokens": 300, "output_tokens": 3, "cost": 0.00003}
    body = {"id": "1", "object": "decisions", "model": "jev", "usage": usage}
    return httpx.Response(200, json={**body, "answers": answers})


class Judge:
    """Gives every explanation a B, unless the test has something else in mind."""

    def __init__(self):
        self.asked = []
        self.answer = lambda _: reply()

    def respond(self, request):
        self.asked.append((str(request.url), json.loads(request.content)))
        return self.answer(self.asked[-1][1]["state"])

    def client(self):
        transport = httpx.MockTransport(self.respond)
        return OpenRouter(
            api_key="a key", server_url=NEVER, client=httpx.Client(transport=transport)
        )

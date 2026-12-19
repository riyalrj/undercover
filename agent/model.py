"""The model the claim agent uses, and how long to wait when a call to it fails."""

import os
from functools import cache

from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "openai/gpt-6-luna"
# A failed model call is tried again after 4, 8, 16 and 32 seconds.
RETRIES = 4
RETRY_DELAY = 4.0
# The model has too much to do just now. The dispatcher waits longer for these.
BUSY = (ModelRateLimitError, ModelTimeoutError)


def choice() -> dict[str, str]:
    """Return the model in MODEL_NAME, or GPT-6 Luna, and its reasoning effort."""
    if name := os.getenv("MODEL_NAME"):
        return {"model": name, "reasoning_effort": "none"}
    return {"model": DEFAULT_MODEL, "reasoning_effort": "low"}


@cache
def chat_model() -> ChatOpenAI:
    """Return the model. No reasoning effort is sent when it is none."""
    chosen = choice()
    effort = chosen["reasoning_effort"]
    return ChatOpenAI(
        model=chosen["model"],
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if effort == "none" else effort,
        timeout=120,
        max_retries=0,
    )

"""The models on OpenRouter, and how long to wait when a call to one fails."""

import os
from functools import cache

from langchain_core.exceptions import ModelRateLimitError, ModelTimeoutError
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
# A failed model call is tried again after 4, 8, 16 and 32 seconds.
RETRIES = 4
RETRY_DELAY = 4.0
# The model has too much to do just now. The dispatcher waits longer for these.
BUSY = (ModelRateLimitError, ModelTimeoutError)


@cache
def chat_model(name: str, effort: str, timeout: float = 120) -> ChatOpenAI:
    """Return a model. No reasoning effort is sent when it is the model's default."""
    return ChatOpenAI(
        model=name,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if effort == "default" else effort,
        timeout=timeout,
        max_retries=0,
    )

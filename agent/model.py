"""The model both agents use, and what happens when a call to it fails."""

import os
from functools import cache

from langchain.agents.middleware import ModelRetryMiddleware
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
# A failed model call is tried again after 4, 8, 16 and 32 seconds, which outlasts
# a limit on requests per minute.
RETRIES = 4
RETRY_DELAY = 4.0


@cache
def chat_model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
        timeout=120,
        max_retries=0,
    )


def retries() -> ModelRetryMiddleware:
    """Try the queue agent's failed model calls again, and raise the last error."""
    return ModelRetryMiddleware(
        max_retries=RETRIES, initial_delay=RETRY_DELAY, on_failure="error"
    )

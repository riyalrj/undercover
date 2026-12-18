"""The UnderCover Agent."""

import json
import os
import re
from collections.abc import Iterator

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, ToolMessage
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from agent import api
from agent.tools import TITLES, claim_tools

load_dotenv(override=True)

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_MODEL = "deepseek/deepseek-v4.1-flash"
# A claim takes about 12 of these: one for each model call and each round of tools.
MAX_STEPS = 40


def model() -> ChatOpenAI:
    """Return the model named in MODEL_NAME, or DeepSeek V4.1 Flash by default."""
    name = os.getenv("MODEL_NAME")
    return ChatOpenAI(
        model=name or DEFAULT_MODEL,
        base_url=OPENROUTER_BASE_URL,
        api_key=SecretStr(os.environ["OPENROUTER_API_KEY"]),
        reasoning_effort=None if name else "low",
    )


def steps(message: BaseMessage) -> Iterator[dict[str, str]]:
    """Turn a message from the run into the steps that the handlers see."""
    if isinstance(message, ToolMessage):
        title = TITLES.get(str(message.name), str(message.name))
        sections = re.findall(r"^## (.+)$", message.text, flags=re.M)
        result = "; ".join(sections) or "result"
        yield {"title": f"{title}: {result}", "detail": message.text}
    elif isinstance(message, AIMessage):
        if message.text:
            yield {"title": "Message", "detail": message.text}
        for call in message.tool_calls:
            detail = json.dumps(call["args"]) if call["args"] else ""
            yield {"title": TITLES.get(call["name"], call["name"]), "detail": detail}


def run(claim_id: str, thread_id: str, llm: BaseChatModel | None = None) -> str:
    """Work one claim, report each step as it happens and return the final reply."""
    url = f"/api/claims/{claim_id}"
    api.post(f"{url}/start", {"thread_id": thread_id})
    agent = create_agent(
        llm or model(),
        tools=claim_tools(claim_id),
        system_prompt=api.get("/api/instructions")["instructions"],
    )
    reply = ""
    for update in agent.stream(
        {"messages": [{"role": "user", "content": f"Decide claim {claim_id}."}]},
        config={"configurable": {"thread_id": thread_id}, "recursion_limit": MAX_STEPS},
        stream_mode="updates",
    ):
        for node in update.values():
            for message in node["messages"]:
                for step in steps(message):
                    api.post(f"{url}/steps", step)
                reply = message.text
    return reply

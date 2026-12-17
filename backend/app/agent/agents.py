from functools import lru_cache

from pydantic_ai import Agent

from app.agent.models import get_chat_model
from app.agent.prompts import SYSTEM_PROMPT


@lru_cache
def get_socratic_agent() -> Agent:
    agent = Agent(model=get_chat_model(), instructions=SYSTEM_PROMPT)
    return agent

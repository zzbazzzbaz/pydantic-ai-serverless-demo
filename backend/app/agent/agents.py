from functools import lru_cache

from pydantic_ai import Agent
from pydantic_ai_harness import Coder

from app.agent.common import get_chat_model, get_e2b_sandbox
from app.agent.prompts import SYSTEM_PROMPT


@lru_cache
def get_socratic_agent() -> Agent:
    agent = Agent(
        model=get_chat_model(),
        instructions=SYSTEM_PROMPT,
        capabilities=[
            get_e2b_sandbox(),
            Coder(repo_context=False),
        ],
    )
    return agent

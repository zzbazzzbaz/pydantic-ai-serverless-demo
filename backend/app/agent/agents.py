from functools import lru_cache

from pydantic_ai import Agent, DeferredToolRequests
from pydantic_ai_harness import Coder

from app.agent.common import get_chat_model, get_e2b_sandbox
from app.agent.prompts.loader import get_socratic_prompt
from app.agent.tools.quiz import ask_understanding_quiz


@lru_cache
def get_socratic_agent() -> Agent[object, str | DeferredToolRequests]:
    agent = Agent(
        name="socratic_tutor",
        model=get_chat_model(),
        instructions=get_socratic_prompt(),
        output_type=[str, DeferredToolRequests],
        tools=[ask_understanding_quiz],
        capabilities=[
            get_e2b_sandbox(),
            Coder(repo_context=False),
        ],
    )
    return agent

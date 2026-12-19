from functools import lru_cache

import e2b
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai_harness import E2BSandbox

from app.core.config import get_settings

SANDBOX_TEMPLATE = "linux-1c1g"
SANDBOX_TIMEOUT_SECONDS = 600


@lru_cache
def get_chat_model() -> OpenAIChatModel:
    settings = get_settings()
    provider = DeepSeekProvider(
        base_url=settings.deepseek_base_url, api_key=settings.deepseek_api_key
    )
    return OpenAIChatModel(settings.deepseek_model_id, provider=provider)


@lru_cache
def get_e2b_client() -> e2b.E2B:
    settings = get_settings()
    return e2b.E2B(
        api_key=settings.e2b_api_key,
        api_url=settings.e2b_api_url,
        domain=settings.e2b_domain,
    )


@lru_cache
def get_e2b_sandbox() -> E2BSandbox:
    return E2BSandbox(
        client=get_e2b_client(),
        template=SANDBOX_TEMPLATE,
        sandbox_timeout=SANDBOX_TIMEOUT_SECONDS,
    )

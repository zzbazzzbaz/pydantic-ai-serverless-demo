from functools import lru_cache

from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider

from app.core.config import get_settings


@lru_cache
def get_chat_model() -> OpenAIChatModel:
    settings = get_settings()
    provider = DeepSeekProvider(
        base_url=settings.deepseek_base_url, api_key=settings.deepseek_api_key
    )
    return OpenAIChatModel(settings.deepseek_model_id, provider=provider)

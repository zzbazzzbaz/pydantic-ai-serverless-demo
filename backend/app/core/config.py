from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        str_min_length=1,
        str_strip_whitespace=True,
    )

    database_url: str

    jwt_secret_key: str

    deepseek_base_url: str
    deepseek_api_key: str
    deepseek_model_id: str

    logfire_token: str

    e2b_api_key: str
    e2b_base_url: str
    e2b_domain: str

    @property
    def sqlalchemy_database_url(self) -> str:
        if self.database_url.startswith("postgresql://"):
            return self.database_url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return self.database_url


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]

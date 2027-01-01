"""Application settings, loaded from the environment via pydantic-settings.

See .env.example for local development and the repo root's .env.example for the
server's settings.
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./local.db"

    # The session cookie is only sent over HTTPS. Browsers make an exception for
    # http://localhost, except Safari: set to false there.
    cookie_secure: bool = True

    # The editor's AI rewrite (routers/ai.py). No key: it answers "indisponível".
    openrouter_api_key: str = ""
    openrouter_model: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()

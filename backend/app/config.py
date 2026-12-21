"""App settings, read from environment variables.

Why: one typed place for every setting, so code never reads os.environ directly.
Docker Compose passes the real values in; the defaults below let the API run on
your machine against the Docker Postgres/Redis (host ports 5433 and 6380).
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    instance_id: str = "api-local"
    database_url: str = "postgresql+asyncpg://krik:change-me@localhost:5433/krikbuzz"
    redis_url: str = "redis://localhost:6380/0"
    cors_origins: str = ""  # comma-separated, e.g. "http://localhost:3000"
    fake_llm: bool = False

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Build the settings once per process and reuse them."""
    return Settings()

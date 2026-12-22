"""App settings, read from environment variables.

Why: one typed place for every setting, so code never reads os.environ directly.
Docker Compose passes the real values in; the defaults below let the API run on
your machine against the Docker Postgres/Redis (host ports 5433 and 6380).
"""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # env_ignore_empty: a line like "SIM_SEED=" in .env means "use the default"
    model_config = SettingsConfigDict(extra="ignore", env_ignore_empty=True)

    instance_id: str = "api-local"
    database_url: str = "postgresql+asyncpg://krik:change-me@localhost:5433/krikbuzz"
    redis_url: str = "redis://localhost:6380/0"
    cors_origins: str = ""  # comma-separated, e.g. "http://localhost:3000"
    fake_llm: bool = False

    # Login tokens. The API refuses to start with a secret that is too short to be safe.
    jwt_secret: str = Field(default="change-me-change-me-change-me-change-me", min_length=32)
    jwt_ttl_minutes: int = 1440

    # Test logins created on startup by app/seed.py
    admin_email: str = "admin@example.com"
    admin_password: str = "change-me"
    demo_fan_email: str = "fan@example.com"
    demo_fan_password: str = "change-me"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Build the settings once per process and reuse them."""
    return Settings()

"""App settings, read from environment variables.

Why: one typed place for every setting, so code never reads os.environ directly.
Docker Compose passes the real values in; the defaults below let the API run on
your machine against the Docker Postgres/Redis (host ports 5433 and 6380).
"""

from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # env_ignore_empty: a line like "SIM_SEED=" in .env means "use the default"
    model_config = SettingsConfigDict(extra="ignore", env_ignore_empty=True)

    instance_id: str = "api-local"
    database_url: str = "postgresql+asyncpg://krik:change-me@localhost:5433/krikbuzz"
    redis_url: str = "redis://localhost:6380/0"
    cors_origins: str = ""  # comma-separated, e.g. "http://localhost:3000"
    site_address: str = ":80"  # what Caddy listens on: the domain on the live server

    # AI. Without a key, that provider is skipped; without any, the fallbacks answer.
    gemini_api_key: SecretStr = SecretStr("")  # SecretStr: printing the settings shows ****
    groq_api_key: SecretStr = SecretStr("")
    fake_llm: bool = False  # tests and CI: fixed answers, no network

    # Login tokens. The API refuses to start with a secret that is too short to be safe.
    jwt_secret: str = Field(default="change-me-change-me-change-me-change-me", min_length=32)
    jwt_ttl_minutes: int = 1440

    # Ball simulator (worker)
    ball_interval_ms: int = 2500  # always kept between 1000 and 2800, see worker/simulator.py
    overs_per_innings: int = Field(default=20, ge=1, le=20)
    sim_seed: int | None = None  # set it to replay the same match every time

    # Test logins created on startup by app/seed.py
    admin_email: str = "admin@example.com"
    admin_password: str = "change-me"
    demo_fan_email: str = "fan@example.com"
    demo_fan_password: str = "change-me"

    @property
    def push_contact(self) -> str:
        """Push services want to know whom to contact if our notifications cause trouble."""
        local = self.site_address.startswith((":", "http"))
        return "mailto:admin@example.com" if local else f"https://{self.site_address}"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Build the settings once per process and reuse them."""
    return Settings()

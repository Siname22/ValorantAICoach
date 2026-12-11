from pydantic import Field
from pydantic_settings import SettingsConfigDict

from backend.providers.base.config import ProviderConfig


class HenrikConfig(ProviderConfig):
    """Configuration for HenrikDev provider, inheriting from Base ProviderConfig."""

    model_config = SettingsConfigDict(env_prefix="HENRIK_")

    api_key: str | None = Field(None, description="API key for HenrikDev")
    base_url: str = Field(
        "https://api.henrikdev.xyz/valorant/v1",
        description="Base URL for HenrikDev API",
    )
    health_region: str = Field("eu", description="Region for the status endpoint")
    retries: int = Field(
        1,
        ge=0,
        le=5,
        description=(
            "Max retries for transient 5xx/network errors only; HTTP 429 is never "
            "retried."
        ),
    )
    rate_limit_per_minute: int = Field(
        24,
        ge=1,
        le=150,
        description=(
            "Conservative local outbound limit (req/min). Default 24 assumes Basic "
            ">=30; set 72 only after Enhanced 90 is confirmed."
        ),
    )
    max_concurrency: int = Field(
        4,
        ge=1,
        le=20,
        description="Maximum concurrent in-flight HTTP requests to HenrikDev.",
    )
    total_timeout_seconds: float = Field(
        12.0,
        gt=0,
        le=60.0,
        description=(
            "Total end-to-end time budget per HenrikDev operation including "
            "limiter/semaphore wait and retries."
        ),
    )

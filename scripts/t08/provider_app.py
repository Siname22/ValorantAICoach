"""Test-only provider boundary. Never copied into the production image."""

# Guards intentionally precede imports of the application.
# ruff: noqa: E402
import os

if os.environ.get("APP_ENV") != "test" or os.environ.get("T08_SYNTHETIC") != "1":
    raise RuntimeError("T08 fixture is restricted to explicit test environments")
for prefix in ("RIOT", "HENRIK", "TRACKER"):
    if os.environ.get(f"{prefix}_ENABLED") != "false" or os.environ.get(
        f"{prefix}_API_KEY"
    ):
        raise RuntimeError("Real providers must remain disabled and keyless")
if os.environ.get("GEMINI_API_KEY"):
    raise RuntimeError("Gemini must remain keyless")

from backend import main
from backend.app.core.config import get_settings
from backend.app.storage.player_service import PersistentPlayerService
from backend.app.storage.repository import SQLPlayerStore
from backend.providers.base.models import ProviderHealth, ProviderStatus
from backend.providers.henrik.exceptions import HenrikError, HenrikRateLimitError
from backend.providers.henrik.models import HenrikMatch, HenrikPlayer, HenrikRank


class SyntheticProvider:
    name = "henrik"

    async def get_account(self, name, tag):
        return HenrikPlayer(
            puuid=f"t08-{name}", name=name, tag=tag, region="eu", account_level=42
        )

    async def get_rank(self, region, name, tag):
        return HenrikRank(tier_name="Gold 1", points=25)

    async def get_matches(self, region, name, tag, **kwargs):
        if name == "Quota":
            raise HenrikRateLimitError("Synthetic quota", retry_after=12)
        if name == "Offline":
            raise HenrikError("Synthetic unavailable")
        if name == "Empty":
            return []
        return [
            HenrikMatch.model_validate(
                {
                    "metadata": {
                        "id": f"t08-{name}-{i}",
                        "map": {"id": "ascent", "name": "Ascent"},
                        "mode": "Competitive",
                        "time": f"2026-12-0{9-i}T18:00:00Z",
                    },
                    "stats": {
                        "kills": kills,
                        "deaths": deaths,
                        "assists": 5,
                        "score": 3000,
                        "character": {"id": "sova", "name": "Sova"},
                        "team": "Blue",
                    },
                    "teams": {"red": 13, "blue": 8},
                }
            )
            for i, (kills, deaths) in enumerate([(14, 16), (14, 16), (15, 16)])
        ]

    async def health_check(self):
        return ProviderHealth(
            status=ProviderStatus.HEALTHY, message="Synthetic test boundary"
        )

    async def close(self):
        pass


def create_test_service():
    settings = get_settings()
    return PersistentPlayerService(
        store=SQLPlayerStore(settings.database_url, ttl_seconds=300, test_mode=False),
        henrik_provider=SyntheticProvider(),
    )


# Replace only the lifespan service factory; routers, auth and storage stay real.
main.create_player_service = create_test_service
app = main.app


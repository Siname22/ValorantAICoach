import httpx
import pytest
from backend.app.core.config import get_settings
from backend.app.dependencies import provider_deps


@pytest.mark.parametrize("database_enabled", ["false", "true"])
def test_henrik_activation_stays_closed_after_service_recreation(
    monkeypatch, database_enabled
):
    def unexpected_provider(*args, **kwargs):
        pytest.fail("Live HenrikDev must never be constructed")

    monkeypatch.setattr(provider_deps, "HenrikProvider", unexpected_provider)
    monkeypatch.setenv("HENRIK_ENABLED", "true")
    monkeypatch.setenv("HENRIK_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("DATABASE_ENABLED", database_enabled)

    def unavailable_store(*args, **kwargs):
        raise RuntimeError("Synthetic PostgreSQL outage")

    monkeypatch.setattr(provider_deps, "SQLPlayerStore", unavailable_store)
    monkeypatch.setenv(
        "DATABASE_URL", "postgresql+psycopg://test:test@127.0.0.1:1/unreachable"
    )
    get_settings.cache_clear()
    try:
        for _ in range(2):
            if database_enabled == "true":
                with pytest.raises(RuntimeError, match="Synthetic PostgreSQL outage"):
                    provider_deps.create_player_service()
            else:
                service = provider_deps.create_player_service()
                assert service.henrik is None
    finally:
        get_settings.cache_clear()


def test_henrik_gate_with_functional_database_store(monkeypatch):
    stores = []

    class WorkingStore:
        def __init__(self, url, **kwargs):
            assert url.startswith("postgresql+psycopg://")
            self.values = {}
            stores.append(self)

        def get(self, key):
            return self.values.get(key)

    def forbidden(*args, **kwargs):
        pytest.fail("No provider construction or external HTTP is permitted")

    monkeypatch.setattr(provider_deps, "SQLPlayerStore", WorkingStore)
    monkeypatch.setattr(provider_deps, "HenrikProvider", forbidden)
    monkeypatch.setattr(httpx.Client, "send", forbidden)
    monkeypatch.setattr(httpx.AsyncClient, "send", forbidden)
    monkeypatch.setenv("DATABASE_ENABLED", "true")
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://test:test@db/synthetic")
    monkeypatch.setenv("HENRIK_ENABLED", "true")
    monkeypatch.setenv("HENRIK_API_KEY", "synthetic-test-key")
    monkeypatch.setenv("RIOT_ENABLED", "false")
    monkeypatch.setenv("TRACKER_ENABLED", "false")
    get_settings.cache_clear()
    try:
        for _ in range(2):
            service = provider_deps.create_player_service()
            assert isinstance(service, provider_deps.PersistentPlayerService)
            assert service.store is stores[-1]
            assert service.store.get("synthetic-missing-key") is None
            assert service.henrik is None
        assert len(stores) == 2
    finally:
        get_settings.cache_clear()

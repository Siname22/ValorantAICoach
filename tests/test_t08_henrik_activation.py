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

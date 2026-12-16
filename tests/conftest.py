"""Shared test isolation fixtures."""

import pytest
from backend.providers.henrik.rate_limit import reset_shared_henrik_state


@pytest.fixture
def riot_mock_transport(monkeypatch):
    """Keep legacy provider contract tests entirely inside their respx router."""
    import httpx
    import respx
    from backend.providers.riot.client import RiotHTTPClient

    monkeypatch.setattr(
        RiotHTTPClient,
        "_transport",
        lambda self: httpx.MockTransport(respx.mock.async_handler),
    )


@pytest.fixture(autouse=True)
def _reset_henrik_shared_coordinator():
    """Ensure process-shared HenrikDev rate limiter state does not leak across tests."""
    reset_shared_henrik_state()
    yield
    reset_shared_henrik_state()

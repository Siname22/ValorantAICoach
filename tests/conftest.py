"""Shared test isolation fixtures."""

import pytest
from backend.providers.henrik.rate_limit import reset_shared_henrik_state


@pytest.fixture(autouse=True)
def _reset_henrik_shared_coordinator():
    """Ensure process-shared HenrikDev rate limiter state does not leak across tests."""
    reset_shared_henrik_state()
    yield
    reset_shared_henrik_state()

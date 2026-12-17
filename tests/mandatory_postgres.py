"""Fail explicitly selected CI suites on empty collection or any skip."""

import os

import pytest


def pytest_sessionfinish(session, exitstatus):
    reporter = session.config.pluginmanager.getplugin("terminalreporter")
    if (
        not session.testscollected
        or reporter.stats.get("skipped")
        or reporter.stats.get("xfailed")
    ):
        session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_sessionstart(session):
    for name in os.environ["REQUIRED_POSTGRES_URLS"].split(","):
        if not os.getenv(name):
            raise pytest.UsageError(f"Missing {name}")

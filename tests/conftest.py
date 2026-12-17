"""Keep the test suite isolated from any locally configured Sentry project."""

import pytest


@pytest.fixture(autouse=True)
def disable_live_monitoring(monkeypatch):
    # python-dotenv does not override an existing environment variable.
    monkeypatch.setenv("SENTRY_DSN", "")

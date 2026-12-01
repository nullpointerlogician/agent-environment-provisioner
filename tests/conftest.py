"""Playwright fixtures for E2E tests against the deployed Hermes Agent."""

import pytest


@pytest.fixture(scope="session")
def base_url():
    """Base URL for the Hermes Agent API endpoint."""
    return "http://localhost:8642"


@pytest.fixture(scope="session")
def dashboard_url():
    """Base URL for the Hermes Dashboard."""
    return "http://localhost:9119"

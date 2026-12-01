"""E2E tests against the deployed Hermes Agent container.

Marked @pytest.mark.e2e so they run separately from the core unit tests.
Requires a running Hermes Agent container (make apply) and Playwright Chromium.
"""

import pytest


@pytest.mark.e2e
def test_dashboard_login_page_loads(page, dashboard_url):
    """The Hermes dashboard login page loads at /login."""
    page.goto(f"{dashboard_url}/login")
    page.wait_for_load_state("networkidle")
    # Dashboard renders a login form
    assert page.locator("input[type='password']").count() >= 1
    assert page.locator("button[type='submit']").count() >= 1

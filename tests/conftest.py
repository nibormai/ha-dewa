"""A stand-in for the DEWA website with invented accounts and values."""

import re

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import (
    AiohttpClientMockResponse,
)

# Import first, so that this folder wins over the test package's own one.
import custom_components.dewa  # noqa: F401

BASE = "https://www.dewa.gov.ae"
LOGIN_PAGE = """
<form id="search"><input name="__RequestVerificationToken" value="other"></form>
<form action="/consumer/my-account/login" id="consumerForm" method="post">
<input name="__RequestVerificationToken" type="hidden" value="login-token" />
<input name="Username"><input name="Password" type="password"></form>"""


def dashboard(accounts):
    """Return a dashboard page listing the accounts."""
    radios = "".join(
        f'<input data-legacy-acc-number="{premise}" name="SelectedAccountNumber" '
        f'type="radio" value="{account}" />'
        for account, premise in accounts
    )
    return (
        '<input name="__RequestVerificationToken" type="hidden" '
        f'value="dash-token" />{radios}'
    )


class FakeDewa:
    """Answers like DEWA and records what was requested."""

    def __init__(self):
        self.password = "right"
        self.accounts = [("2000000001", "600000001")]
        self.move_in = "2026-11-20"
        self.water = True
        self.months = {}
        self.month_requests = []
        self.logins = 0
        self.login_action_page = LOGIN_PAGE
        self.pages_without_form = 0
        self.login_page_loads = 0
        self.down = False

    async def handle(self, method, url, data):
        """Answer one request."""
        path = url.path
        if self.down:
            return AiohttpClientMockResponse(method, url, status=503)
        if path.endswith("/my-account/login") and method.lower() == "post":
            self.logins += 1
            assert data["__RequestVerificationToken"] == "login-token"
            ok = data["Password"] == self.password
            text = dashboard(self.accounts) if ok else LOGIN_PAGE
            return AiohttpClientMockResponse(method, url, text=text)
        if path.endswith("/my-account/login"):
            self.login_page_loads += 1
            if self.login_page_loads <= self.pages_without_form:
                return AiohttpClientMockResponse(method, url, text="<html></html>")
            return AiohttpClientMockResponse(method, url, text=self.login_action_page)
        if path.endswith("/dashboard"):
            return AiohttpClientMockResponse(
                method, url, text=dashboard(self.accounts)
            )
        if path.endswith("/IsSmartMeter"):
            info = {
                "electricitySmartMeter": True,
                "waterSmartMeter": self.water,
                "moveinDate": self.move_in,
            }
            return AiohttpClientMockResponse(
                method, url, json={"success": True, "data": info}
            )
        assert path.endswith("/getreadings")
        assert data["__RequestVerificationToken"] == "dash-token"
        assert data["accountnumber"] == self.accounts[0][1]
        key = (data["rtype"], int(data["year"]), int(data["month"]))
        self.month_requests.append(key)
        if key not in self.months:
            return AiohttpClientMockResponse(
                method, url, json="An unexpected error occurred. Please try again."
            )
        return AiohttpClientMockResponse(method, url, json={"data": self.months[key]})


@pytest.fixture
def dewa(aioclient_mock, monkeypatch):
    """Replace the DEWA website."""
    fake = FakeDewa()
    pattern = re.compile(re.escape(BASE) + ".*")
    aioclient_mock.get(pattern, side_effect=fake.handle)
    aioclient_mock.post(pattern, side_effect=fake.handle)
    monkeypatch.setattr("custom_components.dewa.coordinator._REQUEST_PAUSE", 0)
    monkeypatch.setattr("custom_components.dewa.api.LOGIN_PAGE_PAUSE", 0)
    return fake


@pytest.fixture
def entry():
    """Return a configured account."""
    return MockConfigEntry(
        domain="dewa",
        unique_id="2000000001",
        data={
            "username": "someone",
            "password": "right",
            "account": "2000000001",
            "premise": "600000001",
        },
    )


@pytest.fixture(autouse=True)
def _integration(recorder_mock, enable_custom_integrations):
    """Use a real recorder and allow custom integrations."""

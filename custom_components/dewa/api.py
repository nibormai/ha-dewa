"""Small client for the consumption data on the DEWA customer website."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date
from html.parser import HTMLParser
from typing import Any

import aiohttp
from yarl import URL

from .const import ELECTRICITY, WATER

BASE_URL = URL("https://www.dewa.gov.ae")
LOGIN_PATH = "/en/consumer/my-account/login"
DASHBOARD_PATH = "/en/consumer/my-account/dashboard"
READINGS_PATH = "/api/sitecore/graph/getreadings"
SMART_METER_PATH = "/api/sitecore/AwayMode/IsSmartMeter"
TOKEN_FIELD = "__RequestVerificationToken"
TIMEOUT = aiohttp.ClientTimeout(total=60)
LOGIN_PAGE_ATTEMPTS = 3
LOGIN_PAGE_PAUSE = 15

_READING_TYPE = {ELECTRICITY: "E", WATER: "W"}


class DewaError(Exception):
    """DEWA could not be reached or answered in an unexpected way."""


class DewaAuthError(DewaError):
    """DEWA rejected the username or password."""


@dataclass(frozen=True)
class DewaAccount:
    """A DEWA contract account and the premise it belongs to."""

    account: str
    premise: str


@dataclass(frozen=True)
class DewaMeterInfo:
    """Which smart meters an account has, and since when it is active."""

    utilities: tuple[str, ...]
    move_in: date | None


class _PageParser(HTMLParser):
    """Collect the login form, the first request token and the accounts."""

    def __init__(self) -> None:
        super().__init__()
        self.token: str | None = None
        self.login_token: str | None = None
        self.login_action: str | None = None
        self.accounts: list[DewaAccount] = []
        self._in_login_form = False

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        values = dict(attrs)
        if tag == "form":
            self._in_login_form = values.get("id") == "consumerForm"
            if self._in_login_form:
                self.login_action = values.get("action")
        elif tag == "input":
            name, value = values.get("name"), values.get("value")
            if not value:
                return
            if name == TOKEN_FIELD:
                self.token = self.token or value
                if self._in_login_form:
                    self.login_token = value
            elif name == "SelectedAccountNumber":
                if premise := values.get("data-legacy-acc-number"):
                    self.accounts.append(DewaAccount(value, premise))

    def handle_endtag(self, tag: str) -> None:
        if tag == "form":
            self._in_login_form = False


def _parse(html: str) -> _PageParser:
    parser = _PageParser()
    parser.feed(html)
    return parser


class DewaClient:
    """Log in and read consumption. Uses its own session and cookies."""

    def __init__(
        self, session: aiohttp.ClientSession, username: str, password: str
    ) -> None:
        self._session = session
        self._username = username
        self._password = password
        self._token: str | None = None

    async def async_login(self) -> list[DewaAccount]:
        """Log in and return the accounts of this user."""
        self._session.cookie_jar.clear()
        self._token = None

        # DEWA now and then delivers this page without the form. Nothing has
        # been sent yet, so loading it again cannot count as a failed login.
        for attempt in range(LOGIN_PAGE_ATTEMPTS):
            if attempt:
                await asyncio.sleep(LOGIN_PAGE_PAUSE)
            login = await self._page("GET", BASE_URL.with_path(LOGIN_PATH))
            if login.login_token and login.login_action:
                break
        else:
            raise DewaError("The DEWA login page has no login form")

        # Only ever send the password to DEWA itself.
        target = BASE_URL.join(URL(login.login_action))
        if target.origin() != BASE_URL.origin():
            raise DewaError("The DEWA login form points to another host")

        after_login = await self._page(
            "POST",
            target,
            data={
                TOKEN_FIELD: login.login_token,
                "Username": self._username,
                "Password": self._password,
            },
        )
        if after_login.login_action:
            raise DewaAuthError("DEWA rejected the username or password")

        dashboard = await self._page("GET", BASE_URL.with_path(DASHBOARD_PATH))
        if not dashboard.token or not dashboard.accounts:
            raise DewaError("No account found on the DEWA dashboard")
        self._token = dashboard.token
        return dashboard.accounts

    async def async_meter_info(self, account: str) -> DewaMeterInfo:
        """Return the smart meters and the move-in date of an account."""
        result = await self._json(
            "GET", BASE_URL.with_path(SMART_METER_PATH).with_query(ac=account)
        )
        data = result.get("data")
        if not result.get("success") or not isinstance(data, dict):
            raise DewaError("DEWA returned no meter information")
        utilities = []
        if data.get("electricitySmartMeter"):
            utilities.append(ELECTRICITY)
        if data.get("waterSmartMeter"):
            utilities.append(WATER)
        try:
            move_in = date.fromisoformat(data.get("moveinDate") or "")
        except ValueError:
            move_in = None
        return DewaMeterInfo(tuple(utilities), move_in)

    async def async_month(
        self, premise: str, utility: str, year: int, month: int
    ) -> dict[date, float]:
        """Return the daily values of a month; days without data are left out."""
        if self._token is None:
            raise DewaError("Not logged in")
        result = await self._json(
            "POST",
            BASE_URL.with_path(READINGS_PATH),
            data={
                TOKEN_FIELD: self._token,
                "accountnumber": premise,
                "date": "1",
                "month": str(month),
                "year": str(year),
                "usagetype": "M",
                "rtype": _READING_TYPE[utility],
            },
        )
        values = result.get("data")
        if values is None:
            return {}
        try:
            return {
                date(year, month, day): float(value)
                for day, value in enumerate(values, start=1)
                if value is not None
            }
        except (TypeError, ValueError) as err:
            raise DewaError("DEWA returned unreadable daily values") from err

    async def _json(self, method: str, url: URL, **kwargs: Any) -> dict[str, Any]:
        async with self._request(
            method, url, headers={"X-Requested-With": "XMLHttpRequest"}, **kwargs
        ) as response:
            try:
                response.raise_for_status()
                result = await response.json(content_type=None)
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise DewaError(f"No valid data from {url.path}") from err
        # DEWA reports errors as a plain JSON string with HTTP status 200.
        if not isinstance(result, dict):
            raise DewaError(f"DEWA reported an error for {url.path}")
        return result

    async def _page(self, method: str, url: URL, **kwargs: Any) -> _PageParser:
        """Load a page and read it in a worker thread.

        Parsing whole pages in the event loop would hold up Home Assistant.
        """
        html = await self._text(method, url, **kwargs)
        return await asyncio.to_thread(_parse, html)

    async def _text(self, method: str, url: URL, **kwargs: Any) -> str:
        async with self._request(method, url, **kwargs) as response:
            try:
                response.raise_for_status()
                return await response.text()
            except (aiohttp.ClientError, TimeoutError, ValueError) as err:
                raise DewaError(f"Could not load {url.path}") from err

    def _request(self, method: str, url: URL, **kwargs: Any) -> _Request:
        return _Request(
            self._session.request(method, url, timeout=TIMEOUT, **kwargs), url
        )


class _Request:
    """Turn connection errors into DewaError while opening a request."""

    def __init__(self, context: Any, url: URL) -> None:
        self._context = context
        self._url = url

    async def __aenter__(self) -> aiohttp.ClientResponse:
        try:
            return await self._context.__aenter__()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise DewaError(f"Could not reach DEWA ({self._url.path})") from err

    async def __aexit__(self, *exc_info: object) -> None:
        await self._context.__aexit__(*exc_info)

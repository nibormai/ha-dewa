"""Setting up an account."""

import threading
from unittest.mock import patch

import pytest

from custom_components.dewa import api
from custom_components.dewa.api import DewaError
from custom_components.dewa.config_flow import create_client

LOGIN = {"username": "someone", "password": "right"}


@pytest.fixture(autouse=True)
def _no_setup():
    with patch("custom_components.dewa.async_setup_entry", return_value=True):
        yield


async def start(hass):
    """Open the setup dialog."""
    return await hass.config_entries.flow.async_init(
        "dewa", context={"source": "user"}
    )


async def test_one_account(hass, dewa):
    flow = await start(hass)
    assert flow["description_placeholders"] == {"website": "www.dewa.gov.ae"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["type"] == "create_entry"
    assert result["data"] == {
        **LOGIN, "account": "2000000001", "premise": "600000001"
    }


async def test_wrong_password_then_right(hass, dewa):
    flow = await start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {**LOGIN, "password": "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["type"] == "create_entry"


async def test_dewa_down(hass, dewa):
    dewa.down = True
    flow = await start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_choose_account(hass, dewa):
    dewa.accounts = [("2000000001", "600000001"), ("2000000002", "600000002")]
    flow = await start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["step_id"] == "account"
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"account": "2000000002"}
    )
    assert result["data"]["premise"] == "600000002"


async def test_same_account_twice(hass, dewa, entry):
    entry.add_to_hass(hass)
    flow = await start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], LOGIN)
    assert result["reason"] == "already_configured"


async def test_password_only_goes_to_dewa(hass, dewa):
    dewa.login_action_page = dewa.login_action_page.replace(
        'action="/consumer', 'action="https://example.com/consumer'
    )
    with pytest.raises(DewaError):
        await create_client(hass, "someone", "right").async_login()
    assert dewa.logins == 0


async def test_pages_are_parsed_outside_the_event_loop(hass, dewa, monkeypatch):
    """Parsing whole pages in the event loop would hold up Home Assistant."""
    threads = []
    original = api._parse

    def parse(html):
        threads.append(threading.get_ident())
        return original(html)

    monkeypatch.setattr(api, "_parse", parse)
    await create_client(hass, "someone", "right").async_login()
    assert len(threads) == 3
    assert threading.get_ident() not in threads

"""Unofficial DEWA integration: daily electricity and water consumption."""

from __future__ import annotations

import aiohttp

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.storage import Store

from .api import DewaClient
from .const import DOMAIN
from .coordinator import DewaConfigEntry, DewaCoordinator, missing_data_issue_id

PLATFORMS = [Platform.BUTTON, Platform.SENSOR]


def create_client(hass: HomeAssistant, username: str, password: str) -> DewaClient:
    """Create a client with its own cookies."""
    session = async_create_clientsession(
        hass, cookie_jar=aiohttp.CookieJar(quote_cookie=False)
    )
    return DewaClient(session, username, password)


async def async_setup_entry(hass: HomeAssistant, entry: DewaConfigEntry) -> bool:
    """Set up one DEWA account."""
    client = create_client(hass, entry.data[CONF_USERNAME], entry.data[CONF_PASSWORD])
    coordinator = DewaCoordinator(hass, entry, client)
    await coordinator.async_load()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DewaConfigEntry) -> bool:
    """Unload one DEWA account."""
    ir.async_delete_issue(hass, DOMAIN, missing_data_issue_id(entry))
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_entry(hass: HomeAssistant, entry: DewaConfigEntry) -> None:
    """Delete the stored daily values together with the account."""
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()

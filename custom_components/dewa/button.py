"""Button to fetch missing DEWA data right away."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import DewaConfigEntry
from .entity import DewaEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DewaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the button of one account."""
    async_add_entities([DewaFetchButton(entry.runtime_data, "fetch_now")])


class DewaFetchButton(DewaEntity, ButtonEntity):
    """Fetches yesterday's values if they are still missing."""

    async def async_press(self) -> None:
        """Fetch, or tell why there is nothing to do."""
        await self.coordinator.async_fetch_now()

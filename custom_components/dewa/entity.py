"""Common base of the DEWA entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DewaCoordinator


class DewaEntity(CoordinatorEntity[DewaCoordinator]):
    """Common parts of all DEWA entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DewaCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.account}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.account)},
            name="DEWA",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        """Stay available when a fetch fails: stored values remain correct."""
        return self.coordinator.data is not None

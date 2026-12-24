"""Sensors for DEWA consumption."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, ELECTRICITY
from .coordinator import DewaConfigEntry, DewaCoordinator, DewaData


@dataclass(frozen=True, kw_only=True)
class DewaSensorDescription(SensorEntityDescription):
    """Describes one value per utility."""

    value: Callable[[DewaData, str], float | None]


# Only "total" has a state class. The others would be booked on the wrong day
# in long-term statistics, because DEWA data arrives one day late.
CONSUMPTION = (
    DewaSensorDescription(key="yesterday", value=DewaData.yesterday),
    DewaSensorDescription(key="month", value=DewaData.month),
    DewaSensorDescription(key="last_month", value=DewaData.last_month),
    DewaSensorDescription(
        key="total", value=DewaData.total, state_class=SensorStateClass.TOTAL
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DewaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors of one account."""
    coordinator = entry.runtime_data
    async_add_entities(
        [
            *(
                DewaConsumptionSensor(coordinator, utility, description)
                for utility in coordinator.data.utilities
                for description in CONSUMPTION
            ),
            DewaLastDaySensor(coordinator),
        ]
    )


class DewaEntity(CoordinatorEntity[DewaCoordinator], SensorEntity):
    """Common parts of all DEWA sensors."""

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


class DewaConsumptionSensor(DewaEntity):
    """Consumption of electricity or water over a period."""

    entity_description: DewaSensorDescription

    def __init__(
        self,
        coordinator: DewaCoordinator,
        utility: str,
        description: DewaSensorDescription,
    ) -> None:
        super().__init__(coordinator, f"{utility}_{description.key}")
        self.entity_description = description
        self._utility = utility
        if utility == ELECTRICITY:
            self._attr_device_class = SensorDeviceClass.ENERGY
            self._attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
            self._attr_suggested_display_precision = 2
        else:
            self._attr_device_class = SensorDeviceClass.WATER
            self._attr_native_unit_of_measurement = UnitOfVolume.CUBIC_METERS
            self._attr_suggested_display_precision = 3

    @property
    def native_value(self) -> float | None:
        """Return the consumption."""
        return self.entity_description.value(self.coordinator.data, self._utility)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Tell which day "yesterday" is."""
        if self.entity_description.key == "yesterday":
            return {"date": self.coordinator.data.day.isoformat()}
        return None


class DewaLastDaySensor(DewaEntity):
    """The newest day DEWA has published."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: DewaCoordinator) -> None:
        super().__init__(coordinator, "last_day")

    @property
    def native_value(self) -> date | None:
        """Return the day."""
        return self.coordinator.data.last_day()

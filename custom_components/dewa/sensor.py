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
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import ELECTRICITY
from .coordinator import DewaConfigEntry, DewaCoordinator, DewaData
from .entity import DewaEntity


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
            DewaStatusSensor(coordinator),
        ]
    )


class DewaConsumptionSensor(DewaEntity, SensorEntity):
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


class DewaLastDaySensor(DewaEntity, SensorEntity):
    """The newest day DEWA has published."""

    _attr_device_class = SensorDeviceClass.DATE
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: DewaCoordinator) -> None:
        super().__init__(coordinator, "last_day")

    @property
    def native_value(self) -> date | None:
        """Return the day."""
        return self.coordinator.data.last_day()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return the newest day of each utility."""
        data = self.coordinator.data
        return {
            utility: day.isoformat() if (day := data.last_day_of(utility)) else None
            for utility in data.utilities
        }


class DewaStatusSensor(DewaEntity, SensorEntity):
    """Tells late DEWA data and a failed fetch apart."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = ["up_to_date", "waiting_for_dewa", "fetch_failed"]

    def __init__(self, coordinator: DewaCoordinator) -> None:
        super().__init__(coordinator, "status")

    @property
    def native_value(self) -> str:
        """Return the status."""
        if self.coordinator.fetch_failed:
            return "fetch_failed"
        if self.coordinator.data.complete():
            return "up_to_date"
        return "waiting_for_dewa"

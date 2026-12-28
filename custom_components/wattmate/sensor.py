"""Prisen nu, om den er billig, den næste planlagte maskine og månedens besparelse."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WattMateEntry
from .entity import WattMateEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: WattMateEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    mate = entry.runtime_data
    async_add_entities([Price(mate, "price"), Level(mate, "level"), Next(mate, "next")])
    async_add_entities([Saved(mate, "saved")])


class Price(WattMateEntity, SensorEntity):
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 2

    @property
    def native_unit_of_measurement(self) -> str:
        return f"{self.hass.config.currency}/kWh"

    @property
    def native_value(self) -> float | None:
        price = self.mate.prices.at(self.mate.now)
        return None if price is None else round(price, 4)


class Level(WattMateEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["cheap", "normal", "dear"]  # noqa: RUF012 - sådan gør Home Assistant

    @property
    def native_value(self) -> str | None:
        return self.mate.prices.level(self.mate.now, self.mate.zone)


class Next(WattMateEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def _next(self) -> tuple[str, str] | None:
        rows = [
            (m["plan"]["start"], m["name"]) for m in self.mate.book.machines.values() if m["plan"]
        ]
        return min(rows, default=None)

    @property
    def native_value(self) -> datetime | None:
        return datetime.fromisoformat(found[0]) if (found := self._next()) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"machine": found[1] if (found := self._next()) else None}


class Saved(WattMateEntity, SensorEntity):
    _attr_suggested_display_precision = 2
    _attr_device_class = SensorDeviceClass.MONETARY

    @property
    def native_unit_of_measurement(self) -> str:
        return self.hass.config.currency

    def _month(self) -> dict[str, Any]:
        return self.mate.book.month(self.mate.now, self.mate.zone)

    @property
    def native_value(self) -> float:
        month = self._month()
        return round(month["measured"] + month["guessed"], 2)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        month = self._month()
        return {"measured": month["measured"], "estimated": month["guessed"]}

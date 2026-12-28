"""Fælles for alle enheder."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, SIGNAL
from .coordinator import WattMate


class WattMateEntity(Entity):
    """Opdaterer sig, når noget ændres."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, mate: WattMate, key: str) -> None:
        self.mate = mate
        self._attr_translation_key = key
        self._attr_unique_id = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, "home")}, name="WattMate", entry_type=DeviceEntryType.SERVICE
        )

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(async_dispatcher_connect(self.hass, SIGNAL, self.async_write_ha_state))

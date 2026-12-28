"""Hele husets forbrug: valgt, fundet i energi-overblikket eller kun foreslået."""

from unittest.mock import AsyncMock, patch

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.wattmate import house
from custom_components.wattmate.const import DOMAIN

ENERGY = "homeassistant.components.energy.data.async_get_manager"


def _power(hass: HomeAssistant, entity: str, value: str, unit: str = "W") -> None:
    hass.states.async_set(entity, value, {"unit_of_measurement": unit, "device_class": "power"})


async def _mate(hass: HomeAssistant):
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry.runtime_data


async def test_husets_maaler_bliver_foreslaaet(hass: HomeAssistant) -> None:
    _power(hass, "sensor.plug_tv_power", "80")
    assert house.guess(hass) == ""
    _power(hass, "sensor.watts_live_nuvaerende_elforbrug", "0.42", "kW")
    mate = await _mate(hass)
    assert mate.public()["guess"] == "sensor.watts_live_nuvaerende_elforbrug"
    assert mate.public()["house"] == ""  # aldrig uden et ja
    mate.book.set_settings({"house": "-"})
    assert mate.public()["guess"] == ""
    mate.book.set_settings({"house": "sensor.watts_live_nuvaerende_elforbrug"})
    assert mate.public()["house"] == "sensor.watts_live_nuvaerende_elforbrug"
    assert house.watts(hass.states.get(mate.house)) == 420
    assert house.watts(None) is None


async def test_energi_overblikket_bliver_brugt(hass: HomeAssistant) -> None:
    _power(hass, "sensor.grid", "900")
    mate = await _mate(hass)
    hass.config.components.add("energy")
    manager = AsyncMock()
    for source in (
        {"type": "grid", "stat_rate": "sensor.grid"},
        {"type": "grid", "power": [{"stat_rate": "sensor.grid"}]},
    ):
        manager.data = {"energy_sources": [{"type": "solar", "stat_rate": "sensor.sol"}, source]}
        mate._energy = ""
        with patch(ENERGY, return_value=manager):
            await mate.find_house()
        assert mate.house == "sensor.grid"
    with patch(ENERGY, side_effect=RuntimeError):
        await mate.find_house()
    assert mate.house == "sensor.grid"
    mate.book.set_settings({"house": "-"})
    assert mate.house == ""

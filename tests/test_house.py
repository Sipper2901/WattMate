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


async def test_live(hass, hass_ws_client) -> None:
    """De enheder, der viser deres eget forbrug, og ikke solceller, faser og husets måler."""
    from homeassistant.helpers import area_registry as ar  # noqa: PLC0415
    from homeassistant.helpers import device_registry as dr  # noqa: PLC0415
    from homeassistant.helpers import entity_registry as er  # noqa: PLC0415
    from test_integration import ask  # noqa: PLC0415

    mate = await _mate(hass)
    kitchen = ar.async_get(hass).async_create("Køkken")
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=mate.entry.entry_id, identifiers={("x", "1")}, name="Varmepumpe"
    )
    dr.async_get(hass).async_update_device(device.id, area_id=kitchen.id)
    for name in ("pumpe_power", "pumpe_phase_a_power"):
        er.async_get(hass).async_get_or_create(
            "sensor", "x", name, suggested_object_id=name, device_id=device.id
        )
    power = {"unit_of_measurement": "W", "device_class": "power"}
    for name in ("pumpe_power", "pumpe_phase_a_power", "tv_current_consumption", "solar_power",
                 "p1_meter_power", "hus", "konsol_power"):  # fmt: skip
        hass.states.async_set(f"sensor.{name}", "10", {**power, "friendly_name": name})
    ws = await hass_ws_client(hass)
    mate.book.set_settings({"house": "sensor.hus"})
    rows = {r["id"]: r for r in (await ask(ws, "live"))["result"]["rows"]}
    assert "sensor.hus" not in rows
    shown = {k for k, r in rows.items() if r["show"]}
    assert shown == {"sensor.pumpe_power", "sensor.tv_current_consumption", "sensor.konsol_power"}
    assert rows["sensor.pumpe_power"]["name"] == "Varmepumpe"
    assert rows["sensor.pumpe_power"]["room"] == "Køkken"
    # Ens eget valg går forud
    live = [{"id": "sensor.solar_power", "show": True}, {"id": "sensor.pumpe_power", "show": False}]
    assert (await ask(ws, "settings", {"settings": {"live": live}}))["success"]
    rows = {r["id"]: r["show"] for r in (await ask(ws, "live"))["result"]["rows"]}
    assert rows["sensor.solar_power"] and not rows["sensor.pumpe_power"]
    bad = {"settings": {"live": [{"id": "x"}]}}
    assert (await ask(ws, "settings", bad))["error"]["code"] == "invalid"

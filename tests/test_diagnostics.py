"""Fejlrapporten. Filen er ens i seks af Mate-apps'ene."""

import json
from importlib import import_module
from pathlib import Path

from pytest_homeassistant_custom_component.common import MockConfigEntry

APP = next((Path(__file__).parents[1] / "custom_components").glob("*/hub.py")).parent.name
diagnostics = import_module(f"custom_components.{APP}.diagnostics")


async def test_rapporten_kan_hentes(hass) -> None:
    entry = MockConfigEntry(domain=APP)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    found = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    assert found["version"] and found["apps"] == [APP] and found["data"]
    assert json.loads(json.dumps(found)) == found


async def test_intet_privat_kommer_med(hass) -> None:
    hass.states.async_set("sensor.mettes_vask", "12.5", {"unit_of_measurement": "W"})
    hass.states.async_set("person.mette", "Hos Mette")
    data = {
        "things": {
            "mette": {"name": "Mette", "serial": 123456, "bought": "2026-12-28", "kwh": 2.5},
        },
        "settings": {
            "phones": ["mobile_app_mette"], "address": {"id": 123456},
            "meter": "sensor.mettes_vask",
            "gone": "sensor.mettes_gamle", "who": "person.mette", "latitude": 55.123456,
            "mettes ting": 1,
        },
        "people": [{"name": "Mette", "age": 123456}],
        "runs": [{"kind": "washer", "note": "Mettes note", "on": True}] * 40,
        "kind": "Mette er hjemme",
    }  # fmt: skip
    seen = diagnostics.plain(hass, data)
    text = json.dumps(seen, ensure_ascii=False).lower()
    assert "mette" not in text and "123456" not in text
    assert seen["things"] == {
        "#1": {"name": "tekst", "serial": True, "bought": "2026-12-28", "kwh": 2.5}
    }
    assert seen["settings"]["meter"] == "sensor (12.5, W)"
    assert seen["settings"]["gone"] == "sensor (findes ikke)"
    assert seen["settings"]["who"] == "person (svarer)"
    long = {f"felt_{i}": i for i in range(50)}
    assert diagnostics.plain(hass, {"machines": {"x": long}}) == {"machines": {"#1": long}}
    assert seen["runs"][0] == "40 i alt" and seen["runs"][-1]["kind"] == "washer"

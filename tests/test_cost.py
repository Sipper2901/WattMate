"""Hvad koster det? Strøm, vand og varmt vand lagt sammen."""

import json
import re
from pathlib import Path

import pytest
from test_integration import ask, entry, prices  # noqa: F401

from custom_components.wattmate import cost
from custom_components.wattmate.book import Book, BookError


def test_et_bad() -> None:
    used = cost.use("shower", 8)
    assert used.litres == 72 and used.heat == pytest.approx(2.34, abs=0.01)
    found = cost.total(used, None, "heat", 80, 0.9)
    assert found["lines"] == {"water": 5.76, "heat": pytest.approx(2.11, abs=0.01)}
    assert found["sum"] == pytest.approx(7.87, abs=0.01) and not found["missing"]
    assert cost.warm(used.heat, "power") == used.heat
    assert cost.warm(used.heat, "pump") == used.heat / 3
    unknown = cost.total(used, None, "", None, None)
    assert unknown["sum"] is None and unknown["missing"] == ["water", "heat"]


def test_ens_egne_ting() -> None:
    book = Book()
    thing = {"name": "Spa", "watts": "2.000", "minutes": 90, "litres": "", "hot": False}
    book.set_settings({"things": [thing], "hot": "pump", "hot_price": "0,85"})
    (row,) = book.settings["things"]
    assert row["watts"] in (2000, 2) and cost.own({**row, "watts": 2000}).kwh == 3
    assert Book.restore(book.dump()).settings["things"] == [row]
    for wrong in ({"things": [{}]}, {"things": "x"}, {"hot": "sol"}, {"hot_price": -1}):
        with pytest.raises(BookError):
            book.set_settings(wrong)


def test_navnene_findes_i_skaermen() -> None:
    text = Path("custom_components/wattmate/frontend/cost.js").read_text(encoding="utf-8")
    names = text.split("export const THINGS = {")[1].split("\n};")[0]
    assert re.findall(r"(\w+): \[", names) == list(cost.THINGS)
    for thing in cost.THINGS.values():
        assert thing.usual <= thing.top and thing.unit in ("min", "l", "km", "h", "x")


async def test_priserne(hass, entry, hass_ws_client, freezer) -> None:  # noqa: F811
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2026-12-28T11:00:00+00:00")
    mate = entry.runtime_data
    client = await hass_ws_client(hass)
    none = (await ask(client, "costs"))["result"]
    json.dumps(none)
    assert all(r["sum"] is None for r in none["rows"]) and none["way"] == ""
    prices(hass)
    hass.states.async_set("sensor.vand", "5", {"unit_of_measurement": "m³"})
    flow = {"id": "sensor.vand", "kind": "water", "price": 50, "drain": 30}
    mate.book.set_settings({"price": "sensor.elpris", "flows": [flow], "hot": "power"})
    mate.book.save_machine({"name": "Vasker", "kind": "washer", "hours": 1, "kwh": 1})
    await mate.changed()
    found = await ask(client, "costs", {"amounts": {"oven": 60, "tv": "x", "bath": 9999}})
    assert not found["success"]
    found = (await ask(client, "costs", {"amounts": {"oven": 60}}))["result"]
    rows = {r["id"]: r for r in found["rows"]}
    assert rows["oven"]["amount"] == 60 and rows["oven"]["lines"] == {"power": 2.24}
    assert rows["oven"]["later"]["start"].startswith("2026-12-28T14:00")
    assert rows["shower"]["lines"]["water"] == 5.76 and "heat" not in rows["shower"]["lines"]
    assert rows["garden"]["lines"] == {"water": 36} and rows["garden"]["later"] is None
    assert "washer" not in rows
    mine = next(r for r in found["rows"] if r.get("name") == "Vasker")
    assert mine["lines"] == {"power": 2, "water": 4} and mine["later"]["sum"] == 5

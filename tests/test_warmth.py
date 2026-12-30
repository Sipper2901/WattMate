"""Varmen mod vejret."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.wattmate.book import Book, BookError
from custom_components.wattmate.warmth import against_weather, outdoor, thermometers

ZONE = ZoneInfo("Europe/Copenhagen")
NOW = datetime(2026, 12, 30, 9, 30, tzinfo=ZONE)


def house(days: int, temp, each, water: float = 5.0, gone=()):
    """Et hus, der bruger water om dagen og each pr. graddag."""
    heat, temps = {}, {}
    midnight = NOW.replace(hour=0, minute=0)
    for i in range(1, days + 1):
        if i in gone:
            continue
        start, end = ((midnight - timedelta(days=d)).timestamp() for d in (i, i - 1))
        count = round((end - start) / 3600)
        used = water + max(0.0, 17 - temp(i)) * each(i)
        for h in range(count):
            heat[start + 3600 * h], temps[start + 3600 * h] = used / count, temp(i)
    return heat, temps, NOW


def season(i: int) -> float:
    """Koldere i år (0 grader) end sidste år (4), og varmt om sommeren."""
    return 0.0 if i <= 28 else 20.0 if 120 < i < 250 else 4.0


def test_kun_koldere() -> None:
    row = against_weather(*house(400, season, lambda _: 2.0))
    assert row["since"] == "year" and row["percent"] == 0
    assert (row["temp"], row["temp_before"]) == (0.0, 4.0)
    assert row["used"] == pytest.approx(28 * 39) == row["expect"]
    assert row["before"] == pytest.approx(28 * 31)


def test_bruger_mere() -> None:
    row = against_weather(*house(400, season, lambda i: 2.4 if i <= 28 else 2.0))
    assert row["percent"] == round((5 + 17 * 2.4) / 39 * 100 - 100) == 17
    # Er der ikke et år, er det tiden før
    row = against_weather(*house(90, season, lambda i: 1.6 if i <= 28 else 2.0, 0.0))
    assert row["since"] == "before" and row["percent"] == -20


def test_ikke_nok() -> None:
    assert against_weather({}, {}, NOW) is None
    assert against_weather(*house(40, season, lambda _: 2.0)) is None
    assert against_weather(*house(400, season, lambda _: 2.0, gone=range(1, 7))) is None
    assert against_weather(*house(400, season, lambda _: 0.0, 0.0)) is None  # intet brugt
    warm = house(400, lambda i: 20.0 if i <= 28 else 4.0, lambda _: 2.0)
    assert against_weather(*warm) == {"warm": True}
    assert against_weather(*house(400, lambda _: 20.0, lambda _: 2.0)) is None


async def test_maaleren_ude(hass) -> None:
    room = {"device_class": "temperature", "state_class": "measurement"}
    hass.states.async_set("sensor.stue", "21", {**room, "friendly_name": "Stue"})
    hass.states.async_set("sensor.studet", "21", {**room, "friendly_name": "Studet"})
    assert outdoor("", thermometers(hass)) == ""
    hass.states.async_set("sensor.t1", "3", {**room, "friendly_name": "Udendørs temperatur"})
    hass.states.async_set("sensor.ude", "3", {"device_class": "temperature"})  # ingen historik
    found = thermometers(hass)
    assert [r["id"] for r in found] == ["sensor.t1", "sensor.studet", "sensor.stue"]
    assert outdoor("", found) == "sensor.t1"
    assert (outdoor("-", found), outdoor("sensor.x", found)) == ("", "sensor.x")
    book = Book()
    book.set_settings({"outdoor": "sensor.t1"})
    assert Book.restore(book.dump()).settings["outdoor"] == "sensor.t1"
    for bad in ("light.x", "sensor.", 5):
        with pytest.raises(BookError):
            book.set_settings({"outdoor": bad})

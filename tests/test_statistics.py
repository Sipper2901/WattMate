"""Forbruget læst fra Home Assistants rigtige statistik."""

from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import US_CUSTOMARY_SYSTEM
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from custom_components.wattmate.book import Book, BookError
from custom_components.wattmate.usage import (
    HOUR,
    Usage,
    against_last_year,
    bill,
    energy_flows,
    flow_candidates,
    flows,
    merge_flows,
    running_water,
    unusual,
)


@pytest.fixture(autouse=True)
def _custom():
    """Databasen skal være klar før Home Assistant."""


def meta(entity, unit, *, counter):
    return {
        "statistic_id": entity, "source": "recorder", "name": None,
        "unit_of_measurement": unit, "unit_class": "energy" if counter else "power",
        "has_sum": counter,
        "mean_type": StatisticMeanType.NONE if counter else StatisticMeanType.ARITHMETIC,
    }  # fmt: skip


async def test_to_aar_fra_databasen(recorder_mock, hass) -> None:
    await async_setup_component(hass, "homeassistant", {})
    now = dt_util.now()
    first = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=430)
    times = [first + timedelta(hours=6 * i) for i in range(430 * 4)]
    async_import_statistics(
        hass,
        meta("sensor.taeller", "Wh", counter=True),
        [{"start": t, "state": 500.0 * i, "sum": 500.0 * i} for i, t in enumerate(times)],
    )
    await async_wait_recording_done(hass)
    usage = Usage(hass)
    days = await usage.days(["sensor.taeller", ""], now)
    assert len(days) >= 429 and days[now.date() - timedelta(days=100)] == pytest.approx(2, abs=0.6)
    found = against_last_year(days, {}, now)
    assert found["days"] >= 60 and found["now"] == pytest.approx(found["before"], rel=0.05)
    with patch.object(usage, "_ask", side_effect=AssertionError):  # læses kun én gang om dagen
        assert await usage.days(["sensor.taeller"], now) == days
    assert await usage.days([], now) == {}


async def test_fra_databasen(recorder_mock, hass) -> None:
    await async_setup_component(hass, "homeassistant", {})
    now = dt_util.now()
    first = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=10)
    times = [first + timedelta(hours=i) for i in range(10)]
    # En tæller i Wh og en måler i watt, begge 0,5 kWh i timen
    async_import_statistics(
        hass,
        meta("sensor.taeller", "Wh", counter=True),
        [{"start": t, "state": 500.0 * i, "sum": 500.0 * i} for i, t in enumerate(times)],
    )
    async_import_statistics(
        hass,
        meta("sensor.watt", "W", counter=False),
        [{"start": t, "mean": 500.0, "min": 0, "max": 900} for t in times],
    )
    await async_wait_recording_done(hass)
    reader = Usage(hass)
    for _ in range(2):  # anden gang er de gamle timer husket
        found = await reader.hours(["sensor.taeller", "sensor.watt", "sensor.findes_ikke"], now)
        assert sum(found["sensor.taeller"].values()) == pytest.approx(4.5)
        assert sum(found["sensor.watt"].values()) == pytest.approx(5)
        assert found["sensor.findes_ikke"] == {}


def cubic(entity, unit):
    kind = "volume" if unit in ("m³", "L") else "energy"
    return {**meta(entity, unit, counter=True), "unit_class": kind}


async def test_vand_og_varme(recorder_mock, hass, freezer) -> None:
    await hass.config.async_set_time_zone("Europe/Copenhagen")
    zone = dt_util.get_default_time_zone()
    now = datetime(2026, 12, 29, 6, 10, tzinfo=zone)
    freezer.move_to(now)
    await async_setup_component(hass, "homeassistant", {})
    first = datetime(2026, 12, 28, 18, tzinfo=zone)  # 12 hele timer til kl. 6

    def fill(entity, unit, used, **attributes):
        total, rows = 0.0, [{"start": first - timedelta(hours=1), "state": 0.0, "sum": 0.0}]
        for i, amount in enumerate(used):
            total += amount or 0
            if amount is not None:  # None = Home Assistant var slukket i den time
                rows.append({"start": first + timedelta(hours=i), "state": total, "sum": total})
        async_import_statistics(hass, cubic(entity, unit), rows)
        about = {"unit_of_measurement": unit, "state_class": "total_increasing", **attributes}
        hass.states.async_set(entity, str(total), about)

    evening = [100, 0, 50, 0, 0, 0]
    fill("sensor.utaet", "L", [*evening, *[12] * 6], device_class="water")
    fill("sensor.stille", "m³", [*evening, 0.5, 0, 0.002, 0.002, 0.002, 1], device_class="water")
    fill("sensor.slukket", "L", [*evening, 12, None, 12, 12, 12, 12], device_class="water")
    fill("sensor.fjernvarme", "MWh", [0.01] * 12, device_class="energy")
    fill("sensor.gas", "m³", [1] * 12, device_class="gas")
    fill("sensor.varme_gj", "GJ", [0.036] * 12, device_class="energy")
    fill("sensor.varmemaaler_volumen", "m³", [1] * 12)
    fill("sensor.koeleskab", "kWh", [1] * 12, device_class="energy")
    hass.states.async_set(
        "sensor.vand_nu", "3", {"unit_of_measurement": "L", "state_class": "measurement"}
    )
    await async_wait_recording_done(hass)

    kinds = {r["id"].split(".")[1]: r["kind"] for r in flow_candidates(hass, ["sensor.stille"])}
    assert kinds == {
        "utaet": "water", "slukket": "water", "fjernvarme": "heat", "gas": "heat",
        "varme_gj": "heat", "varmemaaler_volumen": "heat",
    }  # fmt: skip
    book = Book()
    names = {"utaet": 70, "stille": "", "slukket": None, "fjernvarme": "0,8", "varme_gj": 1}
    book.set_settings({"flows": [
        {"id": f"sensor.{k}", "kind": kinds.get(k, "water"), "price": p} for k, p in names.items()
    ]})  # fmt: skip
    reader = Usage(hass)
    found = {r["id"].split(".")[1]: r for r in await flows(reader, book.settings, now)}
    day = {k: r["periods"]["day"] for k, r in found.items()}
    assert day["utaet"]["kwh"] == pytest.approx(0.222) and day["utaet"]["cost"] == 15.54
    assert found["utaet"]["unit"] == "m³" and found["utaet"]["periods"]["today"]["kwh"] == 0.072
    assert day["fjernvarme"]["kwh"] == pytest.approx(120) and day["fjernvarme"]["cost"] == 96
    assert day["varme_gj"]["kwh"] == pytest.approx(120) and found["varme_gj"]["unit"] == "kWh"
    assert day["stille"]["cost"] is None

    # Et halvt døgn er for lidt til et skøn, men måneden indtil nu er der
    assert found["utaet"]["bill"]["now"]["cost"] == 15.54 and not found["utaet"]["bill"]["about"]
    assert found["utaet"]["months"] == [] and found["utaet"]["budget"] == 0
    assert found["stille"]["bill"] is None and found["utaet"]["watch"]

    leaks = await running_water(reader, book.settings, now)
    litres = {k: v[1] if v[1] is None else round(v[1]) for k, v in leaks.items()}
    assert litres == {"sensor.utaet": 60, "sensor.stille": 0, "sensor.slukket": None}
    book.settings["flows"][0]["night"] = False
    assert "sensor.utaet" not in await running_water(reader, book.settings, now)
    assert await energy_flows(hass) == []

    # Prisen på vand er pr. m³, også når måleren tæller i liter. Prisen på gas er pr. dens enhed
    sources = [
        {"type": "water", "stat_energy_from": "sensor.utaet", "number_energy_price": 70},
        {"type": "gas", "stat_energy_from": "sensor.varme_gj", "number_energy_price": 200},
        {"type": "gas", "stat_energy_from": "sensor.gas", "number_energy_price": None},
    ]
    hass.config.components.add("energy")
    manager = SimpleNamespace(data={"energy_sources": sources})
    with patch("homeassistant.components.energy.data.async_get_manager", return_value=manager):
        assert [r["price"] for r in await energy_flows(hass)] == [70, 0.72, None]
        # Hovedmåleren kan også stå som en enhed. Den skal kun med én gang og beholde sin pris
        manager.data["device_consumption_water"] = [
            {"stat_consumption": "sensor.utaet"}, {"stat_consumption": "sensor.stille"},
        ]  # fmt: skip
        both = await energy_flows(hass)
        assert [(r["id"][7:], r["price"]) for r in both] == [
            ("utaet", 70), ("varme_gj", 0.72), ("gas", None), ("stille", None),
        ]  # fmt: skip
        hass.config.units = US_CUSTOMARY_SYSTEM
        assert (await energy_flows(hass))[0]["price"] == pytest.approx(70 / 0.003785, rel=0.01)


async def test_varmen_mod_vejret(recorder_mock, hass) -> None:
    """Hele vejen fra databasen, med en måler ude, der viser fahrenheit."""
    await async_setup_component(hass, "homeassistant", {})
    now = dt_util.now()
    first = now.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=70)
    count = int((now - first).total_seconds() // HOUR)
    times = [first.astimezone(UTC) + timedelta(hours=i) for i in range(count)]
    # 7 grader ude (10 graddage) og 1 kWh i timen, og 2 kWh de sidste fire uger i det samme vejr
    total, rows = 0.0, []
    for when in times:
        total += 2 if when > now - timedelta(days=28) else 1
        rows.append({"start": when, "state": total, "sum": total})
    async_import_statistics(hass, cubic("sensor.varme", "kWh"), rows)
    cold = {**meta("sensor.ude", "°F", counter=False), "unit_class": "temperature"}
    async_import_statistics(
        hass, cold, [{"start": t, "mean": 44.6, "min": 44.6, "max": 44.6} for t in times]
    )
    await async_wait_recording_done(hass)
    book = Book()
    book.set_settings({"flows": [{"id": "sensor.varme", "kind": "heat"}]})
    [row] = await flows(Usage(hass), book.settings, now, "sensor.ude")
    assert row["weather"]["since"] == "before" and row["weather"]["temp"] == 7
    assert 95 <= row["weather"]["percent"] <= 100
    [row] = await flows(Usage(hass), book.settings, now)
    assert row["weather"] is None


def test_ens_egen_pris_gaar_forud() -> None:
    chosen = [{"id": "a", "price": 5.0, "show": False, "night": False, "kind": "water", "name": ""}]
    found = [
        {"id": "a", "name": "", "kind": "water", "price": 7.0},
        {"id": "b", "name": "Hane", "kind": "water", "price": None},
        {"id": "c", "name": "Gas", "kind": "heat", "price": 9.0},
    ]
    a, b, c = merge_flows(chosen, found)
    assert (a["price"], a["known"], a["show"], a["night"]) == (5.0, 7.0, False, False)
    assert (b["price"], b["known"], b["show"], b["night"]) == (None, None, True, True)
    assert (c["price"], c["known"], c["night"]) == (None, 9.0, False)


def test_vand_bliver_sagt_en_gang_om_ugen() -> None:
    book, day = Book(), date(2026, 12, 1)
    book.set_settings({"flows": [{"id": "sensor.v", "kind": "water"}]})
    said = [i for i in range(16) if book.leak("sensor.v", 60, day + timedelta(days=i))]
    assert said == [0, 7, 14] and book.leaks["sensor.v"]["since"] == "2026-12-01"
    assert Book(book.dump()).leaks == book.leaks and not Book.restore(book.dump()).leaks
    assert not book.leak("sensor.v", 0, day) and book.leaks == {}
    assert book.leak("sensor.v", 60, day)
    book.set_settings({"flows": [{"id": "sensor.v", "kind": "water", "night": False}]})
    assert book.leaks == {}
    for bad in ([{"id": "x"}], [{"id": "sensor.a", "kind": "el"}], [{"id": "A b", "kind": "water"}],
                [5], "x", [{"id": "sensor.a", "kind": "heat", "price": -1}]):  # fmt: skip
        with pytest.raises((BookError, KeyError, TypeError)):
            book.set_settings({"flows": bad})


def test_usaedvanligt_forbrug() -> None:
    zone = ZoneInfo("Europe/Copenhagen")
    now = datetime(2026, 4, 10, 6, 10, tzinfo=zone)  # uret blev stillet den 29. marts
    midnight = now.replace(hour=0, minute=0)

    def hours(*days: float) -> dict[float, float]:
        out = {}
        for i, used in enumerate(days, 1):
            start, end = ((midnight - timedelta(days=d)).timestamp() for d in (i, i - 1))
            count = round((end - start) / HOUR)
            out |= {start + HOUR * h: used / count for h in range(count)}
        return out

    calm = [0.3] * 28
    last, usual = unusual(hours(0.9, *calm), now, 0.15)
    assert (round(last, 3), round(usual, 3)) == (0.9, 0.3)
    assert unusual(hours(0.5, *calm), now, 0.15) is None  # ikke så meget mere
    assert unusual(hours(0.9, 0.9, *calm[1:]), now, 0.15) is None  # det er sket for nylig
    assert unusual(hours(0.12, *[0.02] * 28), now, 0.15) is None  # småting
    assert unusual(hours(0.9, *calm[:13]), now, 0.15) is None  # der er målt for kort tid
    some = hours(0.9, *calm)
    for hour in sorted(some)[-5:]:
        del some[hour]  # Home Assistant var slukket i går
    assert unusual(some, now, 0.15) is None


def test_vandregning_med_fast_afgift() -> None:
    now = datetime(2026, 12, 16, tzinfo=UTC)
    start = datetime(2026, 11, 1, tzinfo=UTC).timestamp()
    hours = {start + HOUR * h: 0.01 for h in range(45 * 24)}
    row = bill(hours, dict.fromkeys(hours, 70.0), 1200 / 12, now)
    assert row["now"]["cost"] == pytest.approx(15 * 24 * 0.7)
    assert row["about"]["sum"] == pytest.approx(31 * 24 * 0.7 + 100, abs=1)
    assert row["last"]["sum"] == pytest.approx(30 * 24 * 0.7 + 100)

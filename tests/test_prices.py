"""Priserne: de formater, integrationerne bruger, og den billigste tid."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.wattmate.prices import QUARTER, Prices, ceil, factor, read

DK = ZoneInfo("Europe/Copenhagen")
DAY = datetime(2026, 12, 28, tzinfo=DK)


def hours(values, start=DAY) -> Prices:
    first = start.astimezone(UTC)
    return Prices({first + QUARTER * i: values[i // 4] for i in range(len(values) * 4)})


@pytest.mark.parametrize(
    ("row", "unit", "price"),
    [
        (lambda a, b: {"start": a, "end": b, "value": 1.5}, "DKK/kWh", 1.5),  # Nord Pool
        (lambda a, b: {"hour": a, "price": 1.5}, "kr/kWh", 1.5),  # Energi Data Service
        (lambda a, b: {"t": a.isoformat(), "p": 1.5}, "kr/kWh", 1.5),  # egen MQTT-sensor
        (lambda a, b: {"start_time": str(a), "end_time": str(b), "price_per_kwh": 0.2},
         "€/kWh", 0.2),
        (lambda a, b: {"time": str(a), "price": 1500}, "DKK/MWh", 1.5),
        (lambda a, b: {"startsAt": a.isoformat(), "total": 150}, "øre/kWh", 1.5),
        (lambda a, b: {"start": a, "end": b, "value_inc_vat": 0.3}, None, 0.3),
    ],
)  # fmt: skip
def test_formater(row, unit, price) -> None:
    rows = [row(DAY + timedelta(hours=h), DAY + timedelta(hours=h + 1)) for h in range(24)]
    slots = read({"prices": rows, "forecast": rows * 2, "navn": "x", "today": [1, 2]}, unit, DK)
    assert len(slots) == 96 and min(slots) == DAY
    assert all(p == pytest.approx(price) for p in slots.values())


def test_skaeve_lister() -> None:
    late = (DAY + timedelta(hours=5)).isoformat()
    rows = [{"t": DAY.isoformat(), "p": 1}, {"t": late, "p": 2}, {"t": late, "p": float("nan")}]
    assert len(read({"x": [*rows, {"t": "nej", "p": 1}, {"t": late, "p": True}]}, "", DK)) == 8
    assert read({"x": [1, 2], "y": None, "z": []}, "", DK) == {}
    assert factor("ct/kWh") == 0.01 and factor(None) == 1 and factor("EUR/MWh") == 0.001


def test_kvarter_og_sommertid() -> None:
    # Døgnet med 25 timer: hver time findes kun én gang i UTC
    start = datetime(2026, 10, 25, tzinfo=DK).astimezone(UTC)
    rows = [
        {"start": (start + timedelta(hours=h)).astimezone(DK).isoformat(), "value": h}
        for h in range(25)
    ]
    prices = Prices(read({"raw_today": rows}, "", DK))
    assert len(prices.day(start, DK)) == 100
    assert ceil(DAY + timedelta(seconds=1)) == DAY + QUARTER and ceil(DAY) == DAY


def test_billigste_tid() -> None:
    prices = hours([3, 3, 1, 1, 2, 5, 5, 5])
    best = prices.best(DAY, [0.25] * 8, DK)
    assert best["start"] == DAY + timedelta(hours=2) and best["cost"] == pytest.approx(2)
    assert best["end"] == DAY + timedelta(hours=4)
    # Det meste af forbruget i starten flytter den bedste tid
    best = hours([3, 1, 4, 2, 2, 9]).best(DAY, [1, 0, 0, 0, 0.1, 0, 0, 0], DK)
    assert best["start"] == DAY + timedelta(hours=1)
    assert prices.best(DAY, [1] * 40, DK) is None and Prices().best(DAY, [1], DK) is None
    assert prices.cost(DAY + timedelta(hours=7), [1] * 5) is None


def test_faerdig_senest_og_stille_timer() -> None:
    prices = hours([5, 4, 3, 2, 1, 1] + [3] * 30)
    assert prices.best(DAY, [1] * 4, DK, ready=3 * 60)["end"] == DAY + timedelta(hours=3)
    # Klokken er over tidspunktet, så det er i morgen, der menes
    now = DAY + timedelta(hours=8)
    best = prices.best(now, [1] * 4, DK, ready=3 * 60)
    assert best["start"] == now
    best = prices.best(DAY, [1] * 4, DK, quiet=(23 * 60, 6 * 60))
    assert best["start"] == DAY + timedelta(hours=6)


def test_niveau() -> None:
    prices = hours([1] * 8 + [2] * 8 + [3] * 8)
    at = [prices.level(DAY + timedelta(hours=h), DK) for h in (0, 12, 20)]
    assert at == ["cheap", "normal", "dear"]
    assert hours([1] * 24).level(DAY, DK) == "normal"
    assert prices.level(DAY - timedelta(days=3), DK) is None


def test_stille_timer_midt_i_et_kvarter() -> None:
    prices = hours([1, 1, 1, 5, 5, 5])
    best = prices.best(DAY, [1], DK, quiet=(10, 3 * 60))
    assert best["start"] == DAY + timedelta(hours=3)


def test_egne_graenser() -> None:
    slots = hours([1] * 8 + [2] * 8 + [3] * 8).slots

    def levels(*limits) -> list:
        prices = Prices(slots, limits=limits)
        return [prices.level(DAY + timedelta(hours=h), DK) for h in (0, 12, 20)]

    assert levels(2, 3) == ["cheap", "cheap", "dear"]
    assert levels(0.5, 4) == ["normal"] * 3
    # Den, der ikke er valgt, følger stadig dagen
    assert levels(0.5, None) == ["normal", "normal", "dear"]
    assert levels(None, 2) == ["cheap", "dear", "dear"]


@pytest.mark.parametrize("when", ["0001-01-01T00:00:00", "9999-12-31T23:59:59-12:00"])
def test_en_umulig_dato(when) -> None:
    """Nogle sensorer skriver år 1, når de ikke ved det. Resten af priserne skal stadig bruges."""
    rows = [{"hour": when, "price": 1}, {"hour": DAY.isoformat(), "price": 2}]
    assert set(read({"raw_today": rows}, "kr/kWh", DK).values()) <= {2}

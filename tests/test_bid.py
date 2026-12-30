"""Et tilbud på en elaftale, regnet med husets eget forbrug."""

import json
from datetime import UTC, date, datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from test_integration import ask, entry  # noqa: F401

from custom_components.wattmate import bid, coordinator, danish
from custom_components.wattmate.book import Book

ZONE = ZoneInfo("Europe/Copenhagen")
NOW = datetime(2027, 1, 11, 0, tzinfo=ZONE)
REST = [0.5] * 24
MINE = {"extra": 0.1, "monthly": 30.44}


def used(days: int, kwh: float = 1.0) -> dict[float, float]:
    return {NOW.timestamp() - 3600 * i: kwh for i in range(1, 24 * days + 1)}


def test_fast_pris_og_andet_tillaeg() -> None:
    hours = used(10)
    prices = dict.fromkeys(hours, 1.5)
    known = [["2027-01-01", REST]]
    row = bid.compare(hours, prices, known, MINE, {"fixed": 0.8, "extra": 0, "monthly": 0}, NOW)
    # Timen, der lige er slut, er ikke gjort op endnu
    assert row["kwh"] == 239 and not row["guess"]
    assert row["offer"] == pytest.approx(239 * 1.3) and [m["month"] for m in row["months"]] == [
        "2027-01"
    ]
    assert row["mine"] == pytest.approx(239 * 1.5 + 10, abs=0.1)
    offer = {"fixed": None, "extra": 0.05, "monthly": 60.88}
    row = bid.compare(hours, prices, known, MINE, offer, NOW)
    assert row["offer"] - row["mine"] == pytest.approx(-239 * 0.05 + 10, abs=0.1)
    # Fra før satserne blev husket, bliver de ældste brugt, og det bliver sagt
    row = bid.compare(used(30), dict.fromkeys(used(30), 1.5), known, MINE,
                      {"fixed": 0.8, "extra": 0, "monthly": 0}, NOW)  # fmt: skip
    assert row["guess"] and len(row["months"]) == 2
    for few, price, rate in ((used(5), 1.5, known), (hours, None, known), (hours, 1.5, [])):
        prices = dict.fromkeys(few, price) if price else {}
        assert bid.compare(few, prices, rate, MINE, offer, NOW) is None


def test_satserne_bliver_husket() -> None:
    part = {"spot": 1.0, "supplier": 0.1, "grid": 0.3, "state": 0.1, "tax": 0.1}
    start = datetime(2027, 1, 10, 23, tzinfo=UTC)
    parts = {start + timedelta(minutes=15 * i): part for i in range(96)}
    day = date(2027, 1, 11)
    assert bid.rates(parts, day, ZONE) == REST and bid.fixed(parts.values())
    assert bid.rates(parts, day + timedelta(days=1), ZONE) is None
    known = bid.keep([], day, REST)
    assert bid.keep(known, day + timedelta(days=1), [0.5001] * 24) is known
    newer = bid.keep(known, day + timedelta(days=9), [0.4] * 24)
    assert len(newer) == 2 and bid.keep(newer, day, REST) is newer
    book = Book()
    book.rates = newer
    copy = Book.restore(json.loads(json.dumps(book.dump())), ZONE)
    assert copy.rates == newer
    for bad in ([["x", REST]], [["2027-01-01", [1]]], [["2027-01-01", [-1] * 24]], [1]):
        with pytest.raises((TypeError, ValueError)):
            bid.read(bad)


async def test_tilbuddet_paa_skaermen(hass, entry, hass_ws_client) -> None:  # noqa: F811
    mate, ws = entry.runtime_data, await hass_ws_client(hass)
    raw = {"kind": "hour", "price": "0,02", "monthly": "10"}
    assert (await ask(ws, "bid", {"bid": raw}))["error"]["code"] == "deal"
    deal = {"supplier": "n1_c", "supplier_name": "N1", "product": "v_a", "name": "Vind - A",
            "own": None, "extra": 0.0, "monthly": 20.0}  # fmt: skip
    mate.book.settings.update(price=danish.SOURCE, deal=deal)
    assert (await ask(ws, "bid", {"bid": raw}))["error"]["code"] == "net"
    start = mate.now.replace(minute=0, second=0, microsecond=0) - timedelta(days=1)
    part = {"supplier": 0.1, "grid": 0.3, "state": 0.1, "tax": 0.1}
    mate._parts = {start + timedelta(hours=i): {**part, "spot": i / 10} for i in range(48)}
    mate.book.rates = [["2026-01-01", REST]]
    hours = {mate.now.timestamp() // 3600 * 3600 - 3600 * i: 1.0 for i in range(24 * 9)}
    data = [{}, {}]

    async def house(*_):
        return data

    with patch.object(coordinator, "house_hours", house):
        assert (await ask(ws, "bid", {"bid": raw}))["error"]["code"] == "bid_data"
        data = [hours, dict.fromkeys(hours, 2.0)]
        found = (await ask(ws, "bid", {"bid": raw}))["result"]
        assert found["offer"] < found["mine"] and found["days"] in (8, 9)
        assert (await ask(ws, "bid", {"bid": {**raw, "price": ""}}))["error"]["code"] == "number"
        mate.book.settings["deal"] = {**deal, "own": 1.0}
        assert (await ask(ws, "bid", {"bid": raw}))["error"]["code"] == "bid_fixed"
        found = (await ask(ws, "bid", {"bid": {**raw, "kind": "fixed"}}))["result"]
        assert found["offer"] < found["mine"]

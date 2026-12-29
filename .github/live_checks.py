"""Strømligning og adressesøgningen, læst med appens egen kode."""

import asyncio
import json
import sys
import types
import urllib.error
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import urlencode

# Kun de filer, der ikke kender Home Assistant, så det ikke skal installeres
app = types.ModuleType("wattmate")
app.__path__ = [str(Path(__file__).parents[1] / "custom_components/wattmate")]
sys.modules["wattmate"] = app

from wattmate import danish, water  # noqa: E402


async def get(url: str, **ask: str):
    head = {"User-Agent": "WattMate (+https://github.com/Sipper2901/WattMate)"}
    request = urllib.request.Request(f"{url}?{urlencode(ask)}" if ask else url, headers=head)

    def read():
        try:
            with urllib.request.urlopen(request, timeout=40) as answer:
                return json.load(answer)
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"HTTP {err.code}") from err

    return await asyncio.to_thread(read)


async def deals() -> str:
    grids = danish.suppliers(await get(f"{danish.API}/suppliers"))
    assert len(grids) > 10, f"kun {len(grids)} netselskaber"
    firms = danish.companies(await get(f"{danish.API}/companies", region="DK1"))
    products = [p for f in firms for p in f["products"]]
    assert len(products) > 10, f"kun {len(products)} elaftaler"
    assert any(p["surcharge"] for p in products), "ingen aftale har et tillæg"
    assert any(p["monthly"] for p in products), "ingen aftale har et abonnement"
    grid = next(g for g in grids if g["area"] == "DK1")
    product = next(p for p in products if not p["fixed"])
    start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    ask = {"supplierId": grid["id"], "productId": product["id"], "forecast": "false"}
    slots, parts = danish.prices(
        await get(f"{danish.API}/prices", **ask, **{"from": f"{start:%Y-%m-%dT%H:%M:%S}.000Z"})
    )
    assert len(slots) >= 88, f"kun {len(slots)} kvarter med pris"
    assert datetime.now(UTC) < max(slots) + timedelta(minutes=15), "prisen lige nu mangler"
    for when, price in slots.items():
        assert abs(sum(parts[when].values()) - price) < 0.01, f"delene passer ikke: {parts[when]}"
        assert parts[when]["grid"] and parts[when]["tax"], f"en del mangler: {parts[when]}"
    return f"{len(grids)} netselskaber, {len(products)} aftaler, {len(slots)} kvarter med pris"


async def address() -> str:
    ask = {"tekst": "Rådhuspladsen 1, 1550 København V", "maksimum": "5", "token": danish.TOKEN}
    hits = danish.addresses(await get(f"{danish.ADDRESS}/soeg", **ask))
    found = next((h for h in hits if h["id"]), None)
    assert found, f"intet husnummer i {len(hits)} svar"
    place = danish.point(await get(f"{danish.ADDRESS}/{found['id']}", token=danish.TOKEN))
    assert place, "adressen har intet sted"
    return f"fandt {found['name']}"


async def vandrapport(tool: str, **what: str):
    head = {
        "User-Agent": "WattMate (+https://github.com/Sipper2901/WattMate)",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }
    body = json.dumps(water.ask(tool, **what)).encode()
    request = urllib.request.Request(water.API, body, head)

    def read():
        try:
            with urllib.request.urlopen(request, timeout=40) as answer:
                return water.answer(answer.read().decode())
        except urllib.error.HTTPError as err:
            raise RuntimeError(f"HTTP {err.code}") from err

    return await asyncio.to_thread(read)


async def tap() -> str:
    text = "Flakhaven 2, 5000 Odense C"
    ident = water.first(await vandrapport("find_address", text=text))
    assert ident, "adressen blev ikke fundet"
    found = water.prices(await vandrapport("address_report", id=ident))
    assert found["prices"], "ingen pris"
    price = found["prices"][0]
    assert 3 < price["price"] < 200, f"mærkelig pris: {price}"
    return f"{found['address']}: {price['price']} kr. pr. m³ hos {price['name']}"


async def nearest() -> str:
    ask = {"lat": "55.396", "lon": "10.389", "zoom": "18", "layer": "address", "format": "jsonv2"}
    found = await get(water.NEAR, **ask)
    text = water.house(found)
    assert "Odense" in text, f"fandt {text!r} i {found.get('address') or found}"
    ident = water.first(await vandrapport("find_address", text=text))
    assert ident, f"{text} blev ikke fundet"
    return text


async def green() -> str:
    now, out = datetime.now(UTC), []
    first = danish.floor(now) - timedelta(hours=1)
    # Begge områder på én gang, for Energinet siger nej til mange opkald fra samme sted
    ask = {"filter": json.dumps({"PriceArea": ["DK1", "DK2"]}), "timezone": "utc", "limit": "2000"}
    answer = await get(danish.GREEN, start=f"{first:%Y-%m-%dT%H:%M}", **ask)
    for area in ("DK1", "DK2"):
        found = danish.co2(answer, area)
        assert found, f"{area}: ingen tal"
        assert min(found) == first, f"{area}: begynder {min(found)} og ikke {first}"
        assert danish.floor(now) in found, f"{area}: tallet lige nu mangler"
        assert max(found) > now + timedelta(hours=3), f"{area}: slutter {max(found)}"
        steps = {b - a for a, b in zip(list(found), list(found)[1:], strict=False)}
        assert steps == {timedelta(minutes=15)}, f"{area}: huller {steps}"
        out.append(f"{area}: {len(found)} kvarter, {found[danish.floor(now)]} g nu")
    return ", ".join(out)


CHECKS = {"Strømligning": deals, "Adressesøgningen": address, "CO2-prognosen": green,
          "Vandprisen": tap, "Stedet på kortet": nearest}  # fmt: skip

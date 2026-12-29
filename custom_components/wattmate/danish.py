"""Danske elpriser med alt lagt til: netselskab, elaftale, afgifter og moms. Kender ikke HA.

Priserne kommer fra Strømligning (https://stromligning.dk, CC BY-NC 4.0). Adresser slås op hos
Adressevælgeren (Klimadatastyrelsen)."""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta, tzinfo
from difflib import SequenceMatcher
from typing import Any

from .prices import QUARTER, floor

API = "https://stromligning.dk/api"
GREEN = "https://api.energidataservice.dk/dataset/CO2EmisProg"  # Energinets prognose
ADDRESS = "https://adressevaelger.dk/husnumre"
TOKEN = "adressevaelger123"  # den fælles, åbne nøgle
SOURCE = "stromligning"
VAT = 1.25
UUID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.IGNORECASE)
ROW = re.compile(r"^[\w.-]{1,80}$")  # id på netselskab og elaftale
PARTS = ("spot", "supplier", "grid", "state", "tax")
CHANGED = 0.002  # kr. pr. kWh. Mindre er afrunding


def _dicts(rows: Any) -> Iterable[dict[str, Any]]:
    return (r for r in rows if isinstance(r, dict)) if isinstance(rows, list) else ()


def _amount(value: Any) -> float:
    """Et beløb fra svaret. 0, hvis det mangler."""
    good = isinstance(value, int | float) and not isinstance(value, bool)
    return float(value) if good and math.isfinite(value) else 0.0


def _name(value: Any) -> str:
    return " ".join(str(value or "").split())[:80]


def suppliers(data: Any) -> list[dict[str, str]]:
    """Netselskaberne. De udgåede er sorteret fra."""
    rows = [
        {"id": r["id"], "name": _name(r.get("name")), "area": r["priceArea"]}
        for r in _dicts(data)
        if ROW.match(str(r.get("id") or "")) and r.get("priceArea") in ("DK1", "DK2")
    ]
    alive = [r for r in rows if "udgået" not in r["name"].casefold()]
    return sorted(alive, key=lambda r: r["name"].casefold())


def companies(data: Any) -> list[dict[str, Any]]:
    """Elselskaber og deres aftaler. Beløb er i kroner med moms, som på regningen."""
    out = []
    for company in _dicts(data):
        products = []
        for p in _dicts(company.get("products")):
            kind = p.get("productType")
            if kind not in ("variable", "fixed") or not ROW.match(str(p.get("id") or "")):
                continue
            products.append(
                {
                    "id": p["id"],
                    "name": _name(p.get("name")) or p["id"],
                    "fixed": kind == "fixed",
                    # Er prisen låst fra den dag, aftalen blev lavet, kender kun kunden den
                    "ask": kind == "fixed" and p.get("fixedPriceKind") != "period",
                    "surcharge": round(_amount(p.get("consumptionSurcharge")) * VAT, 4),
                    "monthly": round(_amount(p.get("subscriptionMonthly")) * VAT, 2),
                }
            )
        if products and (name := _name(company.get("name"))):
            products.sort(key=lambda p: p["name"].casefold())
            out.append({"name": name, "products": products})
    return sorted(out, key=lambda c: c["name"].casefold())


def compare(firms: list[dict[str, Any]], deal: dict[str, Any], kwh: float) -> dict[str, Any]:
    """De billigste aftaler med timepris, og hvad de koster mod ens egen med kwh om måneden.

    Strømmen, nettet og afgifterne koster det samme hos alle, så forskellen er kun tillægget og
    abonnementet. En fast pris kan ikke sammenlignes, for ingen kender timepriserne på forhånd."""
    rows = [
        {
            "firm": c["name"],
            "name": p["name"],
            "surcharge": p["surcharge"],
            "monthly": p["monthly"],
            "cost": round(p["surcharge"] * kwh + p["monthly"], 2),
            "id": p["id"],
        }
        for c in firms
        for p in c["products"]
        if not p["fixed"]
    ]
    known = {p["id"]: p for c in firms for p in c["products"]}
    own = known.get(deal["product"])
    fixed = own["fixed"] if own else deal["own"] is not None
    mine = None
    if own and not fixed:
        mine = next(r for r in rows if r["id"] == own["id"])
    elif not deal["product"]:  # aftalen er ikke på listen, men tillægget er skrevet
        cost = round(deal["extra"] * kwh + deal["monthly"], 2)
        mine = {"surcharge": deal["extra"], "monthly": deal["monthly"], "cost": cost}
    out = {"kwh": round(kwh), "fixed": fixed, "mine": mine, "near": []}
    others = sorted((r for r in rows if r is not mine), key=lambda r: (r["cost"], r["firm"]))
    if deal["product"] and own is None:  # væk fra listen: er der en, der ligner, hos den samme?
        old = deal["name"].casefold()
        same = [r for r in others if old.startswith(f"{r['firm']} - ".casefold())]
        same.sort(
            key=lambda r: (
                -SequenceMatcher(None, old, f"{r['firm']} - {r['name']}".casefold()).ratio()
            )
        )
        out["near"] = same[:3]
    return {**out, "best": [r for r in others if r not in out["near"]][:5]}


def prices(data: Any) -> tuple[dict[datetime, float], dict[datetime, dict[str, float]]]:
    """({kvarter: pris med alt}, {kvarter: hvad prisen består af}). Alle beløb er med moms."""
    slots: dict[datetime, float] = {}
    parts: dict[datetime, dict[str, float]] = {}
    for row in _dicts(data.get("prices") if isinstance(data, dict) else None):
        try:
            start = datetime.fromisoformat(row["date"])
            price = row["price"]["total"]
            detail = row["details"]
            send = detail["transmission"]
            part = {
                "spot": _amount(detail["electricity"]["total"]),
                "supplier": _amount(detail["surcharge"]["total"]),
                "grid": _amount(detail["distribution"]["total"]),
                "state": _amount(send["systemTariff"]["total"])
                + _amount(send["netTariff"]["total"]),
                "tax": _amount(detail["electricityTax"]["total"]),
            }
        except (KeyError, TypeError, ValueError):
            continue
        if start.tzinfo is None or isinstance(price, bool) or not isinstance(price, int | float):
            continue
        if not math.isfinite(price) or row.get("forecast"):
            continue
        try:
            start = start.astimezone(UTC)
        except OverflowError:
            continue
        for i in range(4 if row.get("resolution") == "1h" else 1):
            slots[start + QUARTER * i] = float(price)
            parts[start + QUARTER * i] = part
    return slots, parts


def changes(
    parts: dict[datetime, dict[str, float]], day: date, zone: tzinfo
) -> dict[str, tuple[float, float]]:
    """Det, der er blevet dyrere eller billigere fra dagen før: {del: (før, nu)} pr. kWh.

    Samme klokkeslæt holdes op mod hinanden, for nettariffen skifter hen over dagen. Strømmen
    selv er ikke med, for den er ny hver dag."""
    days: tuple[dict[str, dict[str, float]], ...] = ({}, {})
    for start, part in parts.items():
        local = start.astimezone(zone)
        if (day - local.date()).days in (0, 1):
            days[1 - (day - local.date()).days][f"{local:%H:%M}"] = part
    clocks = days[0].keys() & days[1].keys()
    if len(clocks) < 92:  # en hel dag, også når uret stilles
        return {}
    out = {}
    for key in PARTS[1:]:
        old, new = (sum(d[c][key] for c in clocks) / len(clocks) for d in days)
        if abs(new - old) >= CHANGED:
            out[key] = (round(old, 4), round(new, 4))
    return out


def addresses(data: Any) -> list[dict[str, str | None]]:
    """Svaret på en søgning. Et vejnavn uden nummer har intet id, så der skal søges videre."""
    out = []
    for hit in _dicts(data.get("fund") if isinstance(data, dict) else None):
        if name := _name(hit.get("titel")):
            number = hit.get("type") == "husnummer" and UUID.match(str(hit.get("id") or ""))
            out.append({"id": hit["id"] if number else None, "name": name})
    return out[:10]


def point(data: Any) -> tuple[float, float] | None:
    """Husnummerets adgangspunkt (UTM zone 32) som bredde- og længdegrad."""
    try:
        at = data["husnummer"]["adgangspunkt"]["koordinater"]
        lat, lon = _to_wgs84(float(at["x"]), float(at["y"]))
    except (KeyError, TypeError, ValueError):
        return None
    return (lat, lon) if inside(lat, lon) else None


def inside(lat: float, lon: float) -> bool:
    """Ligger stedet i eller lige ved Danmark?"""
    return 54 < lat < 58.5 and 7.5 < lon < 15.6


def area(lat: float, lon: float) -> str:
    """Vest eller øst for Storebælt, som er to forskellige elnet. Læsø og Anholt hører til vest."""
    return "DK2" if lon > 10.97 and lat < 56.4 else "DK1"


def co2(data: Any, place: str) -> dict[datetime, float]:
    """{kvarter: gram CO₂ pr. kWh}. Energinet giver et tal for hvert femte minut."""
    found: dict[datetime, list[float]] = {}
    for row in _dicts(data.get("records") if isinstance(data, dict) else None):
        gram = row.get("CO2Emission")
        if row.get("PriceArea") != place or isinstance(gram, bool):
            continue
        if not isinstance(gram, int | float) or not 0 <= gram < 2000:
            continue
        try:
            when = datetime.fromisoformat(str(row.get("Minutes5UTC"))).replace(tzinfo=UTC)
        except ValueError:
            continue
        found.setdefault(floor(when), []).append(float(gram))
    return {k: round(sum(v) / len(v), 1) for k, v in sorted(found.items())}


def _to_wgs84(east: float, north: float) -> tuple[float, float]:
    a, f = 6378137.0, 1 / 298.257222101
    k0, e2 = 0.9996, f * (2 - f)
    ep2 = e2 / (1 - e2)
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    mu = north / k0 / (a * (1 - e2 / 4 - 3 * e2**2 / 64 - 5 * e2**3 / 256))
    p = (
        mu
        + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
        + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
        + (151 * e1**3 / 96) * math.sin(6 * mu)
    )
    c, t = ep2 * math.cos(p) ** 2, math.tan(p) ** 2
    n = a / math.sqrt(1 - e2 * math.sin(p) ** 2)
    r = a * (1 - e2) / (1 - e2 * math.sin(p) ** 2) ** 1.5
    d = (east - 500000) / (n * k0)
    lat = p - (n * math.tan(p) / r) * (
        d**2 / 2
        - (5 + 3 * t + 10 * c - 4 * c**2 - 9 * ep2) * d**4 / 24
        + (61 + 90 * t + 298 * c + 45 * t**2 - 252 * ep2 - 3 * c**2) * d**6 / 720
    )
    lon = (
        d
        - (1 + 2 * t + c) * d**3 / 6
        + (5 - 2 * c + 28 * t - 3 * c**2 + 8 * ep2 + 24 * t**2) * d**5 / 120
    ) / math.cos(p)
    return math.degrees(lat), 9 + math.degrees(lon)


def next_try(now: datetime, end: datetime | None, spread: float) -> datetime:
    """Hvornår der skal hentes igen. now er lokal tid, og spread (0-1) er tilfældig, så alle, der
    bruger appen, ikke spørger i det samme sekund."""
    noon = now.replace(hour=13, minute=2, second=0, microsecond=0) + timedelta(minutes=25 * spread)
    tomorrow = (now + timedelta(days=1)).replace(hour=20, minute=0, second=0, microsecond=0)
    if end is not None and end > tomorrow:  # morgendagens priser er her
        return noon + timedelta(days=1)
    if now < noon:
        return noon
    # De plejer at komme lidt over 13, så dér spørges der oftere
    wait = 10 + 5 * spread if now.hour < 15 else 20 + 15 * spread
    return now + timedelta(minutes=wait)

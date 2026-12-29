"""Hvad drikkevandet koster på en adresse. Kender ikke HA.

Priserne kommer fra Vandrapport.dk, som læser dem i forsyningernes egne takstblade. De må bruges,
når Vandrapport.dk står som kilde med et link. Spildevand er ikke med. Hjemmets adresse findes ud
fra dets sted på kortet hos OpenStreetMap."""

from __future__ import annotations

import json
import math
from typing import Any

from .danish import UUID

API = "https://vandrapport.dk/mcp"
SITE = "https://vandrapport.dk/"
NEAR = "https://nominatim.openstreetmap.org/reverse"
TOWNS = ("city", "town", "village", "municipality")


def ask(tool: str, **what: str) -> dict[str, Any]:
    """Spørgsmålet, som det skal sendes."""
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": what},
    }


def answer(text: str) -> dict[str, Any]:
    """Svaret. Det kommer som JSON eller som en strøm med én linje data. Tomt = det fandtes ikke."""
    if not text.lstrip().startswith("{"):
        rows = [line[5:] for line in text.splitlines() if line.startswith("data:")]
        text = rows[-1] if rows else ""
    data = json.loads(text)
    result = data.get("result") if isinstance(data, dict) else None
    if not isinstance(result, dict):
        raise ValueError("no result")
    found = result.get("structuredContent")
    return found if isinstance(found, dict) and not result.get("isError") else {}


def _dicts(rows: Any) -> list[dict[str, Any]]:
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def _text(value: Any) -> str:
    return " ".join(str(value or "").split())[:120]


def _number(value: Any, top: float) -> float | None:
    good = isinstance(value, int | float) and not isinstance(value, bool)
    return round(float(value), 4) if good and math.isfinite(value) and 0 <= value <= top else None


def house(data: Any) -> str:
    """Adressen på det nærmeste hus, som man ville skrive den. Uden nummer er vejen nok: den får
    vand fra det samme værk. Tom, hvis der ikke er en vej."""
    at = data.get("address") if isinstance(data, dict) else None
    if not isinstance(at, dict) or at.get("country_code") != "dk":
        return ""
    road, number, code = (_text(at.get(k)) for k in ("road", "house_number", "postcode"))
    town = next((t for k in TOWNS if (t := _text(at.get(k)))), "")
    return f"{f'{road} {number}'.strip()}, {code} {town}".strip() if road and code else ""


def first(data: dict[str, Any]) -> str:
    """Id'et på den adresse, der passer bedst."""
    hits = [data.get("unambiguous"), *_dicts(data.get("hits"))]
    ids = [str(h.get("id") or "") for h in hits if isinstance(h, dict)]
    return next((i for i in ids if UUID.match(i)), "")


def prices(data: dict[str, Any]) -> dict[str, Any]:
    """Adressen og det, vandet koster dér. Blandt flere takster går den nuværende forud."""
    where = data["address"] if isinstance(data.get("address"), dict) else {}
    found: dict[tuple[str, str], dict[str, Any]] = {}
    rows = sorted(_dicts(data.get("prices")), key=lambda r: bool(r.get("next")))
    for row in rows:
        price, name = _number(row.get("pricePerM3Incl"), 1000), _text(row.get("utility"))
        if not price or not name:
            continue
        area = _text(row.get("priceArea"))
        found.setdefault(
            (name, area),
            {
                "name": name,
                "area": area,
                "price": price,
                "fee": _number(row.get("fixedPerYearIncl"), 100_000) or 0.0,
                "stale": bool(row.get("stale")),
            },
        )
    ident = str(where.get("id") or "")
    return {
        "id": ident if UUID.match(ident) else "",
        "address": _text(where.get("address")),
        "prices": list(found.values())[:10],
    }

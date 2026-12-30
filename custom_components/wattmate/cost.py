"""Hvad koster det? Et bad, en vask eller en time med ovnen: strøm, vand og varmt vand lagt sammen.

Tallene er typiske. Har man selv en maskine, der er målt, bliver dens egne tal brugt i stedet.
Kender ikke Home Assistant."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, NamedTuple

LITRE = 1.163 / 1000  # kWh, der skal til at varme én liter vand én grad op
COLD = 10  # °C i hanen
PUMP = 3.0  # så meget varme giver en varmepumpe for hver kWh strøm
WAYS = ("", "power", "pump", "heat")  # hvordan vandet bliver varmet. Tom = det vides ikke


class Thing(NamedTuple):
    unit: str  # det, der tælles: min, l, km, h eller x (gange)
    usual: float
    top: float
    each: float = 0  # kWh pr. stk.
    base: float = 0  # kWh lige meget hvad, fx at varme ovnen op
    litres: float = 0  # pr. stk.
    warm: int = 0  # °C. 0 = koldt
    hours: float = 0  # pr. stk.
    start: float = 0  # timer oveni


THINGS: dict[str, Thing] = {
    "shower": Thing("min", 8, 120, litres=9, warm=38, hours=1 / 60),
    "bath": Thing("l", 150, 1000, litres=1, warm=38, start=0.25),
    "washer": Thing("x", 1, 20, each=0.8, litres=50, hours=2.5),
    "dryer": Thing("x", 1, 20, each=1.8, hours=2.5),
    "dishwasher": Thing("x", 1, 20, each=0.9, litres=10, hours=3),
    "sink": Thing("l", 15, 200, litres=1, warm=45, start=0.25),
    "oven": Thing("min", 45, 600, each=0.012, base=0.4, hours=1 / 60, start=1 / 6),
    "airfryer": Thing("min", 20, 240, each=0.02, hours=1 / 60),
    "hob": Thing("min", 30, 600, each=0.015, hours=1 / 60),
    "kettle": Thing("l", 1, 50, each=0.11, litres=1, start=0.1),
    "coffee": Thing("x", 1, 20, each=0.15, litres=1.2, start=0.25),
    "tv": Thing("h", 3, 24, each=0.1, hours=1),
    "gaming": Thing("h", 3, 24, each=0.35, hours=1),
    "radiator": Thing("h", 2, 24, each=1.5, hours=1),
    "vacuum": Thing("min", 30, 600, each=0.012, hours=1 / 60),
    "iron": Thing("min", 30, 600, each=0.015, hours=1 / 60),
    "car": Thing("km", 20, 1000, each=0.18, hours=0.18 / 11),
    "garden": Thing("min", 30, 1440, litres=15, hours=1 / 60),
    "toilet": Thing("x", 1, 100, litres=6, start=0.01),
}  # fmt: skip
OWN = {"washer": 50.0, "dishwasher": 10.0}  # liter, en maskine bruger, når den er ens egen


class Use(NamedTuple):
    """Hvad noget bruger."""

    hours: float
    kwh: float
    litres: float
    heat: float  # kWh varme i det varme vand


def use(key: str, amount: float) -> Use:
    thing = THINGS[key]
    litres = thing.litres * amount
    heat = litres * LITRE * (thing.warm - COLD) if thing.warm else 0.0
    kwh = thing.base + thing.each * amount
    return Use(max(thing.start + thing.hours * amount, 0.01), kwh, litres, heat)


def own(thing: Mapping[str, Any]) -> Use:
    """Noget, man selv har skrevet: watt, minutter og liter."""
    hours = thing["minutes"] / 60
    heat = thing["litres"] * LITRE * (38 - COLD) if thing["hot"] else 0.0
    return Use(max(hours, 0.01), thing["watts"] / 1000 * hours, thing["litres"], heat)


def warm(heat: float, way: str) -> float:
    """Den strøm, der skal til at varme vandet. 0, når det ikke er strøm, der gør det."""
    return heat / PUMP if way == "pump" else heat if way == "power" else 0.0


def total(
    used: Use, power: float | None, way: str, water: float | None, heat: float | None
) -> dict[str, Any]:
    """Prisen delt op. None = den kendes ikke, og så står der, hvad der mangler.

    power er prisen for al strømmen, water er pr. m³, og heat er pr. kWh varme."""
    lines: dict[str, float | None] = {}
    if used.kwh or warm(used.heat, way):
        lines["power"] = power
    if used.litres:
        lines["water"] = None if water is None else water * used.litres / 1000
    if used.heat and way not in ("power", "pump"):
        lines["heat"] = heat * used.heat if way == "heat" and heat is not None else None
    known = [v for v in lines.values() if v is not None]
    return {
        "sum": round(sum(known), 4) if known else None,
        "lines": {k: None if v is None else round(v, 4) for k, v in lines.items()},
        "missing": [k for k, v in lines.items() if v is None],
    }

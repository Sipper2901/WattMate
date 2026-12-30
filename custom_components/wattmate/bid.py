"""Hvad jeres eget forbrug ville have kostet med en anden elaftale. Kender ikke Home Assistant.

Net og afgifter koster det samme hos alle elselskaber. De bliver derfor trukket fra den pris, der
var i hver time, og det, der er tilbage, er strømmen og elselskabets tillæg."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import date, datetime, tzinfo
from typing import Any

HOUR = 3600
LEAST = 7  # dage, der skal være målt
MONTH = 30.44  # dage
MAX_RATES = 24
SAME = 0.0015  # kr. pr. kWh. Mindre er afrunding

type Rates = list[list[Any]]  # [[dagen, det begyndte: "2027-01-01", [24 timer: net og afgifter]]]


def rates(
    parts: Mapping[datetime, Mapping[str, float]], day: date, zone: tzinfo
) -> list[float] | None:
    """Net og afgifter i hver af dagens 24 timer. None, hvis dagen ikke er hel."""
    found: dict[int, list[float]] = {}
    for start, part in parts.items():
        local = start.astimezone(zone)
        if local.date() == day:
            found.setdefault(local.hour, []).append(part["grid"] + part["state"] + part["tax"])
    if len(found) < 24:
        return None
    return [round(sum(found[h]) / len(found[h]), 4) for h in range(24)]


def keep(known: Rates, day: date, new: list[float] | None) -> Rates:
    """Husk satserne, når de er nye. De skifter kun nogle få gange om året."""
    if new is None or (known and known[-1][0] >= day.isoformat()):
        return known
    if known and all(abs(a - b) < SAME for a, b in zip(known[-1][1], new, strict=True)):
        return known
    return [*known, [day.isoformat(), new]][-MAX_RATES:]


def read(raw: Any) -> Rates:
    """Satserne fra en backup."""
    out: Rates = []
    for day, hours in list(raw or [])[-MAX_RATES:]:
        row = [round(float(x), 4) for x in hours]
        if len(row) != 24 or not all(0 <= x < 100 for x in row):
            raise ValueError
        out.append([date.fromisoformat(day).isoformat(), row])
    return sorted(out)


def fixed(parts: Iterable[Mapping[str, float]]) -> bool:
    """Koster strømmen det samme hele tiden, er det en fast pris."""
    spot = {round(p["spot"], 3) for p in parts}
    return len(spot) == 1


def compare(
    hours: Mapping[float, float],
    prices: Mapping[float, float],
    known: Rates,
    mine: Mapping[str, float],
    offer: Mapping[str, Any],
    now: datetime,
) -> dict[str, Any] | None:
    """Det samme forbrug med ens egen aftale og med tilbuddet. None: for lidt er målt.

    mine: {extra: tillæg, monthly}. offer: {fixed: pris pr. kWh eller None, extra, monthly}. Alt
    er med moms."""
    last = now.timestamp() // HOUR * HOUR - HOUR
    rows = {h: k for h, k in hours.items() if h < last and h in prices}
    if not rows or not known or (days := (last - min(rows)) / HOUR / 24) < LEAST:
        return None
    guess, months = False, {}
    for hour, kwh in sorted(rows.items()):
        local = datetime.fromtimestamp(hour, now.tzinfo)
        day, price = local.date().isoformat(), prices[hour]
        if offer["fixed"] is None:
            new = price - mine["extra"] + offer["extra"]
        else:
            rate = next((r for r in reversed(known) if r[0] <= day), None)
            guess, rate = guess or rate is None, rate or known[0]
            new = rate[1][local.hour] + offer["fixed"]
        row = months.setdefault(day[:7], [0.0, 0.0, 0.0, 0])
        row[0] += kwh
        row[1] += kwh * price
        row[2] += kwh * new
        row[3] += 1
    out = []
    for month, (kwh, cost, new, n) in months.items():
        share = n / 24 / MONTH  # abonnementet for den del af måneden, der er med
        out.append({"month": month, "kwh": round(kwh, 1),
                    "mine": round(cost + share * mine["monthly"], 2),
                    "offer": round(new + share * offer["monthly"], 2)})  # fmt: skip
    total = {k: round(sum(r[k] for r in out), 2) for k in ("kwh", "mine", "offer")}
    return {**total, "days": round(days), "months": out[-13:], "guess": guess}

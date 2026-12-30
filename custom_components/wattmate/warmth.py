"""Varmen i forhold til vejret: bruger I mere, eller er det bare koldere?

Det regnes med graddage: hver grad, det er under 17 °C ude på en dag, er én. Det varme vand skal
også laves om sommeren, så det bliver trukket fra først."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant, callback

WARM = 17.0  # °C. Er det varmere ude, skal huset ikke varmes op
SPAN = 28  # dage, der bliver sammenlignet
ENOUGH = 24  # så mange af dem skal der være målt
COLD = 40.0  # graddage. Er der færre, er der for lidt varme at sammenligne
SUMMER = 7  # så mange varme dage skal der til at kende forbruget af varmt vand
FULL = 22  # timer. Så mange skal der være målt på et døgn
OUTSIDE = re.compile(r"\bude|udend|_ude(_|\b)|outdoor|outside|udeluft|utetemp")


@callback
def thermometers(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Temperaturmålere med historik. Dem, der lyder som om de sidder ude, står først."""
    rows = []
    for state in hass.states.async_all("sensor"):
        if (
            state.attributes.get("device_class") != "temperature"
            or state.attributes.get("state_class") != "measurement"
        ):
            continue
        words = f"{state.entity_id} {state.name}".casefold()
        out = bool(OUTSIDE.search(words))
        rows.append({"id": state.entity_id, "name": str(state.name), "out": out})
    return sorted(rows, key=lambda r: (not r["out"], r["name"].casefold()))


def outdoor(chosen: str, found: Iterable[Mapping[str, Any]]) -> str:
    """Den valgte måler. Er der ikke valgt en, den første, der lyder rigtig. "-" er slået fra."""
    if chosen:
        return "" if chosen == "-" else chosen
    return next((r["id"] for r in found if r["out"]), "")


def _days(hours: Mapping[float, float], now: datetime) -> dict[date, list[float]]:
    """Hele døgn efter uret derhjemme, uden i dag."""
    rows: dict[date, list[float]] = {}
    for hour, value in hours.items():
        rows.setdefault(datetime.fromtimestamp(hour, now.tzinfo).date(), []).append(value)
    return {d: r for d, r in rows.items() if len(r) >= FULL and d < now.date()}


def against_weather(
    heat: Mapping[float, float], temps: Mapping[float, float], now: datetime
) -> dict[str, Any] | None:
    """De sidste fire uger mod de samme uger sidste år, eller mod tiden før, når det mangler.

    expect er det, I ville have brugt i det her vejr, hvis huset var, som det var dengang."""
    used = {d: sum(r) for d, r in _days(heat, now).items()}
    degrees = {d: sum(r) / len(r) for d, r in _days(temps, now).items()}
    days = {d: (used[d], degrees[d]) for d in used.keys() & degrees.keys()}
    today = now.date()
    recent = [d for i in range(1, SPAN + 1) if (d := today - timedelta(days=i)) in days]
    if len(recent) < ENOUGH:
        return None
    year = [d for i in range(1, SPAN + 1) if (d := today - timedelta(days=i + 364)) in days]
    earlier = [d for d in days if d < today - timedelta(days=SPAN)]

    def cold(rows: list[date]) -> float:
        return sum(max(0.0, WARM - days[d][1]) for d in rows)

    since = "year" if len(year) >= ENOUGH and cold(year) >= COLD else "before"
    old = year if since == "year" else earlier
    if len(old) < ENOUGH or cold(old) < COLD:
        return None
    if cold(recent) < COLD:
        return {"warm": True}
    summer = sorted(days[d][0] for d in days if days[d][1] >= WARM)
    before = sum(days[d][0] for d in old)
    water = summer[len(summer) // 2] if len(summer) >= SUMMER else 0.0
    water = min(water, before / len(old))
    each = (before - water * len(old)) / cold(old)  # pr. graddag
    expect = water * len(recent) + each * cold(recent)
    if expect <= 0:
        return None
    spent = sum(days[d][0] for d in recent)
    return {
        "warm": False,
        "since": since,
        "days": len(recent),
        "used": round(spent, 3),
        "before": round(before / len(old) * len(recent), 3),
        "expect": round(expect, 3),
        "percent": round((spent / expect - 1) * 100),
        "temp": round(sum(days[d][1] for d in recent) / len(recent), 1),
        "temp_before": round(sum(days[d][1] for d in old) / len(old), 1),
    }

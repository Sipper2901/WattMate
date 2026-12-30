"""Det, der ser ud til at være glemt tændt: en enhed, der kører meget længere, end den plejer."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime
from typing import Any

from .usage import HOUR, Hours, Usage, always, energy_overview, merge

LEAST = 4  # timer. Noget, der er tændt kortere, er ikke glemt
CLEAR = 0.05  # kWh i timen mere end i hvile, før noget er tændt


def left_on(hours: Hours, now: datetime) -> dict[str, float] | None:
    """Har noget kørt i flere timer i træk, end det plejer? Så er det måske glemt tændt."""
    idle = always(hours, now)
    if idle is None:
        return None
    limit = idle / 1000 + CLEAR
    last = start = now.timestamp() // HOUR * HOUR - HOUR  # den sidste hele time
    while hours.get(start, 0) > limit:
        start -= HOUR
    ran = int((last - start) // HOUR)
    if ran < LEAST:
        return None
    before = {h: k for h, k in hours.items() if start - 28 * 24 * HOUR <= h <= start}
    if len(before) < 14 * 24:
        return None
    usual = run = 0
    for i in range(28 * 24):
        run = run + 1 if before.get(start - i * HOUR, 0) > limit else 0
        usual = max(usual, run)
    if ran < usual + 2 or ran < usual * 1.5:
        return None
    return {"start": start + HOUR, "ran": ran, "usual": usual, "watts": round(hours[last] * 1000)}


async def forgotten(
    usage: Usage, settings: Mapping[str, Any], now: datetime
) -> dict[str, dict[str, Any]]:
    """{måler: navnet, og hvor længe den har kørt} for det, der måske er glemt tændt."""
    _, _, devices = await energy_overview(usage.hass)
    meters = [m for m in merge(settings["meters"], devices) if m["show"]]
    hours = await usage.hours([m["id"] for m in meters], now)
    out = {}
    for meter in meters:
        if found := left_on(hours.get(meter["id"], {}), now):
            state = usage.hass.states.get(meter["id"])
            out[meter["id"]] = {
                "name": meter["name"] or (str(state.name) if state else meter["id"]),
                **found,
            }
    return out

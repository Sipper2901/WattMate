"""Husbatteriet: hvornår det betaler sig at lade det op og at bruge af det.

Planen er regnet time for time over de kendte priser. For hver time og hvert niveau i batteriet
findes det billigste, så planen er den bedste, der findes med de tal, man har skrevet."""

from __future__ import annotations

import math
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any

from .prices import QUARTER, Prices

HOUR = timedelta(hours=1)
STEPS = 100  # så mange trin er batteriet højst delt i
SMALL = 1e-9


def _hours(prices: Prices, now: datetime) -> list[tuple[datetime, float, float, float]]:
    """(timens start, resten af timen fra 0 til 1, prisen, egen sol til overs i kWh)."""
    out, hour = [], now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    while prices.end and hour < prices.end:
        slots = [hour + QUARTER * i for i in range(4)]
        left = [s for s in slots if s + QUARTER > now]
        rows = [p for s in left if (p := prices.at(s)) is not None]
        if len(rows) < len(left):
            break  # planen skal hænge sammen
        sun = sum(prices.sun.get(s, 0.0) for s in left)
        part = min(1.0, (hour + HOUR - now) / HOUR)
        out.append((hour, part, sum(rows) / len(rows), sun))
        hour += HOUR
    return out


def plan(
    prices: Prices,
    now: datetime,
    setup: Mapping[str, float],
    level: float | None,
    use: Mapping[int, float],
    zone: tzinfo,
) -> dict[str, Any] | None:
    """Den bedste plan fra nu af.

    setup = size (kWh), power (kW), loss (% tabt fra ind til ud), keep (% der altid skal være
    tilbage) og wear (slid pr. kWh). level er i procent, og use er husets kWh i hver af døgnets
    timer. None = der er ingen priser."""
    rows = _hours(prices, now)
    size, power = setup["size"], setup["power"]
    if not rows or size <= 0 or power <= 0:
        return None
    step = max(power / 4, size / STEPS)
    floor_at = math.ceil(size * setup["keep"] / 100 / step - SMALL)
    top = max(int(size / step + SMALL), floor_at)
    begin = min(max(round(size * (level or 0) / 100 / step), 0), top)
    good, sell = 1 - setup["loss"] / 100, prices.sell

    def cost(i: int, move: int) -> float:
        """Det, det koster (eller sparer, når det er minus) at flytte så mange trin i timen."""
        hour, _, price, sun = rows[i]
        kwh = abs(move) * step
        if move > 0:
            buy = kwh / good  # der skal mere ind, end der kommer ud igen
            own = min(buy, sun) if sell < price else 0.0
            return own * sell + (buy - own) * price
        home = min(kwh, use.get(hour.astimezone(zone).hour, 0.0))
        return -home * price - (kwh - home) * min(sell, price) + kwh * setup["wear"]

    # Det, der er tilbage til sidst, er kun den billigste strøm værd, så intet bliver gemt for meget
    last = max(0.0, min(r[2] for r in rows)) * good
    worth = [-last * step * n for n in range(top + 1)]
    moves: list[list[int]] = []
    for i in reversed(range(len(rows))):
        most = int(power * rows[i][1] / step + SMALL)
        new, pick = [], []
        for n in range(top + 1):
            low = -min(most, max(n - floor_at, 0))
            best, move = worth[n], 0
            for m in range(low, min(most, top - n) + 1):
                if m and (total := cost(i, m) + worth[n + m]) < best - 1e-6:
                    best, move = total, m
            new.append(best)
            pick.append(move)
        worth = new
        moves.append(pick)
    moves.reverse()

    n, gain, parts = begin, 0.0, []
    for i, (hour, _, price, _) in enumerate(rows):
        move = moves[i][n]
        gain -= cost(i, move) if move else 0.0
        n += move
        what = "charge" if move > 0 else "use" if move < 0 else ""
        if not what:
            continue
        kwh = abs(move) * step
        if parts and parts[-1]["what"] == what and parts[-1]["end"] == hour:
            row = parts[-1]
            row.update(end=hour + HOUR, kwh=row["kwh"] + kwh, sum=row["sum"] + kwh * price)
        else:
            parts.append({"what": what, "start": max(hour, now), "end": hour + HOUR, "kwh": kwh,
                          "sum": kwh * price})  # fmt: skip
    # Det, der er lagt til side eller brugt af lageret, tælles med til den samme værdi
    gain += (n - begin) * step * last
    return {
        "parts": [
            {"what": p["what"], "start": p["start"].isoformat(), "end": p["end"].isoformat(),
             "kwh": round(p["kwh"], 2), "price": round(p["sum"] / p["kwh"], 4)}
            for p in parts
        ],
        "gain": round(gain, 2),
    }  # fmt: skip


def doing(found: Mapping[str, Any] | None, now: datetime) -> str:
    """Det, batteriet skal lige nu: "charge", "use" eller "rest"."""
    for part in (found or {}).get("parts", []):
        if datetime.fromisoformat(part["start"]) <= now < datetime.fromisoformat(part["end"]):
            return str(part["what"])
    return "rest"

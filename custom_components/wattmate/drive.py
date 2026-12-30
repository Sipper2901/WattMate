"""Ladeplanen til elbilen: de billigste timer, før man skal køre. Kender ikke Home Assistant.

Laderen må gerne holde pause, så planen kan bestå af flere stykker. Der skiftes højst én gang i
timen, så hverken bil eller lader bliver tændt og slukket hele tiden."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

from .prices import KILO, QUARTER, Prices, floor, moment, within

HOUR = timedelta(hours=1)
CHARGER = 11.0  # kW, når laderens styrke ikke er skrevet
SMALL = 0.02  # kWh. Mindre er afrunding
WEEK = 7

type Slot = tuple[datetime, float, float, float | None]  # (start, kWh, vægt, pris pr. kWh)


def departure(
    days: list[int | None], tour: Mapping[str, Any] | None, now: datetime, zone: tzinfo
) -> datetime | None:
    """Næste gang, bilen skal køre.

    days er klokkeslæt fra mandag til søndag i minutter. tour gælder i stedet for den dag, den er
    lavet til, og uden et klokkeslæt bliver bilen hjemme den dag."""
    today = now.astimezone(zone).date()
    for ahead in range(WEEK + 1):
        day = today + timedelta(days=ahead)
        own = bool(tour and tour["day"] == day.isoformat())
        at = tour["at"] if own and tour else days[day.weekday()]
        if at is not None and (when := moment(day, at, zone)) > now:
            return when
    return None


def expired(tour: Mapping[str, Any], today: date) -> bool:
    return date.fromisoformat(tour["day"]) < today


def _slots(
    prices: Prices, now: datetime, until: datetime, power: float, quiet: Any, zone: tzinfo
) -> tuple[list[Slot], bool]:
    """Kvartererne, der kan lades i, og om noget af prisen er et gæt."""
    known = [p for s, p in prices.slots.items() if s + QUARTER > now]
    middle = sum(known) / len(known) if known else 0.0
    gas = list(prices.co2.values())
    air = sum(gas) / len(gas) if gas else 0.0
    out: list[Slot] = []
    guess, slot = False, floor(now)
    while slot < until:
        hours = (min(slot + QUARTER, until) - max(slot, now)) / HOUR
        local, start = slot.astimezone(zone), slot
        slot += QUARTER
        if hours <= 0 or (quiet and within(local.hour * 60 + local.minute, *quiet)):
            continue
        kwh, price = power * hours, prices.at(start)
        guess = guess or price is None
        paid = None if price is None else prices.pay(start, price, kwh) / kwh
        gram = prices.co2.get(start, air) / 1000
        weight = middle if paid is None else paid
        if prices.green == "green" and gas:
            weight = gram
        elif prices.green == "mix":
            weight += gram * KILO
        if prices.crowded(start, [kwh]):
            weight += 1000  # kun hvis der ikke er plads andre steder
        out.append((start, kwh, weight, paid))
    return out, guess


def _pieces(slots: list[Slot], kwh: float) -> list[Slot]:
    """De billigste timer. Den sidste bliver kun brugt delvist og ligger op ad en af de andre."""
    hours: dict[datetime, list[Slot]] = {}
    for row in slots:
        hours.setdefault(row[0].replace(minute=0), []).append(row)

    def price(hour: datetime) -> tuple[float, datetime]:
        rows = hours[hour]
        return round(sum(r[1] * r[2] for r in rows) / sum(r[1] for r in rows), 4), hour

    chosen: dict[datetime, list[Slot]] = {}
    left = kwh
    for hour in sorted(hours, key=price):
        rows = hours[hour]
        if (size := sum(r[1] for r in rows)) > left + SMALL:
            if hour - HOUR not in chosen and hour + HOUR in chosen:
                rows = rows[::-1]
            part = []
            for row in rows:
                if left <= SMALL:
                    break
                part.append(row)
                left -= row[1]
            chosen[hour] = part
            break
        chosen[hour] = rows
        left -= size
        if left <= SMALL:
            break
    return sorted(r for rows in chosen.values() for r in rows)


def _whole(slots: list[Slot], kwh: float) -> list[Slot]:
    """Det billigste i ét stykke."""
    best: tuple[float, list[Slot]] | None = None
    for i in range(len(slots)):
        left, cost, rows = kwh, 0.0, []
        for row in slots[i:]:
            if rows and row[0] - rows[-1][0] > QUARTER:
                break  # de stille timer ligger imellem
            rows.append(row)
            cost += min(row[1], left) * row[2]
            left -= row[1]
            if left <= SMALL:
                break
        if left <= SMALL and (best is None or cost < best[0] - 1e-6):
            best = cost, rows
    return best[1] if best else slots


def _cost(rows: list[Slot], kwh: float) -> float | None:
    """Prisen for det, der mangler. None, hvis noget af den ikke kendes endnu."""
    total = 0.0
    for _, size, _, price in rows:
        if price is None:
            return None
        used = min(size, kwh)
        total += used * price
        kwh -= used
    return round(total, 2)


def plan(
    prices: Prices,
    now: datetime,
    until: datetime,
    kwh: float,
    power: float,
    zone: tzinfo,
    split: bool = True,
    rush: bool = False,
    quiet: tuple[int, int] | None = None,
) -> dict[str, Any]:
    """Hvornår der skal lades før until. rush = lad fra nu af, uanset prisen.

    short er det, der ikke kan nås. guess er, om nogle af priserne ikke er kommet endnu."""
    slots, guess = _slots(prices, now, until, power, None if rush else quiet, zone)
    direct = []
    left = kwh
    for row in slots:
        if left <= SMALL:
            break
        direct.append(row)
        left -= row[1]
    if kwh <= SMALL:
        rows: list[Slot] = []
    elif rush or left > SMALL:
        rows = direct
    else:
        rows = _pieces(slots, kwh) if split else _whole(slots, kwh)
    parts: list[dict[str, Any]] = []
    rest = kwh
    for start, size, _, _ in rows:
        used = min(size, max(rest, 0.0))
        rest -= used
        begin, end = max(start, now), min(start + QUARTER, until)
        if parts and parts[-1]["end"] == begin:
            parts[-1].update(end=end, kwh=parts[-1]["kwh"] + used)
        else:
            parts.append({"start": begin, "end": end, "kwh": used})
    return {
        "until": until,
        "kwh": round(kwh, 2),
        "parts": parts,
        "slots": {r[0]: r[1] for r in rows},
        "now": bool(rows) and rows[0][0] <= now,
        "cost": _cost(rows, kwh),
        "direct": _cost(direct, kwh),
        "short": round(max(left, 0.0), 2) if kwh > SMALL and left > SMALL else 0.0,
        "guess": guess,
    }

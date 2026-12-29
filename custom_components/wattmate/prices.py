"""Elpriser: læs dem fra andre integrationers sensorer, og regn med dem. Kender ikke HA."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Iterable, Mapping
from datetime import UTC, datetime, timedelta, tzinfo
from itertools import pairwise
from typing import Any

QUARTER = timedelta(minutes=15)
# De navne, integrationerne bruger (Nord Pool, Energi Data Service, Strømligning, EPEX Spot,
# ENTSO-e, Tibber, Octopus, Amber). Den første, der findes, bliver brugt.
START = (
    "start",
    "start_time",
    "hour",
    "startsAt",
    "starts_at",
    "from",
    "time",
    "datetime",
    "t",
)
END = ("end", "end_time", "to", "till")
PRICE = ("value_inc_vat", "total", "value", "price", "price_per_kwh", "per_kwh", "p")
GUESSES = ("forecast",)  # gæt på priser, der ikke er kendt endnu
KILO = 2.0  # kr. pr. kg CO₂, når både prisen og CO₂ skal tælle. 100 g vejer som 20 øre
CENTS = ("øre", "öre", "ore", "ct", "cent", "cents", "c", "p", "gr", "¢")


def factor(unit: Any) -> float:
    """Hvad en pris skal ganges med for at blive hele kroner eller euro pr. kWh."""
    money, _, energy = str(unit or "").casefold().partition("/")
    per = {"mwh": 1 / 1000, "wh": 1000}.get(energy.strip(), 1)
    return per * (1 / 100 if money.strip() in CENTS else 1)


def _time(value: Any, zone: tzinfo) -> datetime | None:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return None
    # Nogle sensorer skriver år 1 eller 9999, når de ikke ved det
    if not isinstance(value, datetime) or not 2000 < value.year < 2100:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=zone)).astimezone(UTC)


def _pick(row: Mapping[str, Any], names: Iterable[str]) -> Any:
    return next((row[n] for n in names if row.get(n) is not None), None)


def _list(rows: Any, zone: tzinfo) -> list[tuple[datetime, datetime, float]]:
    """En liste af priser som (fra, til, pris). Tom, hvis det er noget andet."""
    if not isinstance(rows, list | tuple):
        return []
    found = []
    for row in rows:
        if not isinstance(row, Mapping):
            return []
        start, price = _time(_pick(row, START), zone), _pick(row, PRICE)
        if start is None or isinstance(price, bool) or not isinstance(price, int | float):
            continue
        if math.isfinite(price):
            found.append((start, _time(_pick(row, END), zone), float(price)))
    found.sort(key=lambda r: r[0])
    # Uden et sluttidspunkt varer en pris til den næste. Den sidste varer som den før
    steps = [b[0] - a[0] for a, b in pairwise(found) if b[0] > a[0]]
    step = min([*steps, timedelta(hours=1)])
    out = []
    for i, (start, end, price) in enumerate(found):
        if end is None or end <= start:
            end = min(found[i + 1][0], start + step) if i + 1 < len(found) else start + step
        if start < end <= start + timedelta(hours=24):
            out.append((start, end, price))
    return out


def read(attributes: Mapping[str, Any], unit: Any, zone: tzinfo) -> dict[datetime, float]:
    """Alle priser i en sensors attributter, delt op i kvarter: {start: pris pr. kWh}"""
    times = factor(unit)
    out: dict[datetime, float] = {}
    for name, rows in attributes.items():
        if name in GUESSES:
            continue
        for start, end, price in _list(rows, zone):
            while start < end:
                out[start] = round(price * times, 6)
                start += QUARTER
    return out


class Prices:
    """Kendte priser pr. kvarter, og den strøm fra egne solceller, der bliver til overs."""

    def __init__(
        self,
        slots: Mapping[datetime, float] | None = None,
        sun: Mapping[datetime, float] | None = None,  # kWh til overs i hvert kvarter
        sell: float = 0.0,  # det, man får for en kWh, der bliver sendt ud på nettet
        limits: tuple[float | None, float | None] = (None, None),  # (billig til, dyr fra)
        co2: Mapping[datetime, float] | None = None,  # gram pr. kWh i hvert kvarter
    ) -> None:
        self.slots = dict(sorted((slots or {}).items()))
        self.sun = dict(sun or {})
        self.sell = sell
        self.limits = limits
        self.co2 = dict(co2 or {})
        self.green = ""  # "" = den billigste tid, "mix" = begge dele, "green" = mindst CO₂
        self.busy: dict[datetime, float] = {}  # kWh, andre maskiner bruger i kvarteret
        self.cap = 0.0  # så mange kW må der højst bruges på én gang. 0 = lige meget
        self._starts = list(self.slots)

    def beside(self, busy: Mapping[datetime, float], cap: float, green: str = "") -> Prices:
        """Det samme, men når andre maskiner allerede har taget noget af solen og pladsen."""
        sun = {k: max(0.0, v - busy.get(k, 0)) for k, v in self.sun.items()}
        new = Prices(self.slots, sun, self.sell, co2=self.co2)
        new.busy, new.cap, new.green = dict(busy), cap, green
        return new

    def grams(self, start: datetime, shape: list[float]) -> float | None:
        """CO₂ fra en kørsel i gram. Egen sol udleder ikke noget. None = det vides ikke."""
        total = 0.0
        for i, kwh in enumerate(shape):
            slot = floor(start + QUARTER * i + QUARTER / 2)
            if (gram := self.co2.get(slot)) is None:
                return None
            total += max(0.0, kwh - self.sun.get(slot, 0.0)) * gram
        return total

    def varies(self, when: datetime, zone: tzinfo) -> bool:
        """Er der noget at vinde ved at vente i dag, eller er alle tider næsten lige gode?"""
        date = when.astimezone(zone).date()
        gas = [g for s, g in self.co2.items() if s.astimezone(zone).date() == date]
        rows = {"": [self.day(when, zone)], "green": [gas or self.day(when, zone)]}
        return any(
            row and max(row) - min(row) >= 0.1 * max(abs(sum(row) / len(row)), 0.01)
            for row in rows.get(self.green, [self.day(when, zone), gas])
        )

    def _pay(self, slot: datetime, price: float, kwh: float) -> float:
        """Prisen for strøm i ét kvarter. Den fra solen koster kun det, man ellers fik for den."""
        free = min(kwh, self.sun.get(slot, 0.0)) if self.sell < price else 0.0
        return free * self.sell + (kwh - free) * price

    def live(self, when: datetime, watts: float) -> float | None:
        """Prisen for én kWh lige nu til noget, der bruger så mange watt."""
        price, quarter = self.at(when), max(watts, 1) / 4000
        if price is None or not self.sun:
            return price
        return self._pay(floor(when), price, quarter) / quarter

    def free(self, start: datetime, shape: list[float]) -> float:
        """Hvor stor en del af strømmen der kommer fra ens egne solceller, fra 0 til 1."""
        used = sum(
            min(kwh, self.sun.get(floor(start + QUARTER * i + QUARTER / 2), 0.0))
            for i, kwh in enumerate(shape)
        )
        return used / sum(shape) if sum(shape) else 0.0

    def crowded(self, start: datetime, shape: list[float]) -> bool:
        """Bliver der brugt for meget på én gang sammen med de andre maskiner?"""
        if not self.cap or not self.busy:
            return False
        for i, kwh in enumerate(shape):
            other = self.busy.get(floor(start + QUARTER * i + QUARTER / 2), 0.0)
            if other > 0 and (other + kwh) * 4 > self.cap:
                return True
        return False

    def at(self, when: datetime) -> float | None:
        i = bisect_right(self._starts, when) - 1
        if i < 0 or when >= self._starts[i] + QUARTER:
            return None
        return self.slots[self._starts[i]]

    @property
    def end(self) -> datetime | None:
        return self._starts[-1] + QUARTER if self._starts else None

    def cost(self, start: datetime, shape: list[float]) -> float | None:
        """Prisen for en kørsel, hvor shape er kWh for hvert kvarter. None = prisen mangler."""
        total = 0.0
        for i, kwh in enumerate(shape):
            middle = start + QUARTER * i + QUARTER / 2
            price = self.at(middle)
            if price is None:
                return None
            total += self._pay(floor(middle), price, kwh) if self.sun else price * kwh
        return total

    def day(self, when: datetime, zone: tzinfo) -> list[float]:
        """Alle priser i det døgn, tidspunktet ligger i."""
        date = when.astimezone(zone).date()
        return [p for s, p in self.slots.items() if s.astimezone(zone).date() == date]

    def average(self, when: datetime, zone: tzinfo) -> float | None:
        rows = self.day(when, zone)
        return sum(rows) / len(rows) if rows else None

    def level(self, when: datetime, zone: tzinfo, price: float | None = None) -> str | None:
        """ "cheap", "normal" eller "dear": efter ens egne grænser, ellers resten af dagen."""
        rows = self.day(when, zone)
        price = self.at(when) if price is None else price
        if price is None or not rows:
            return None
        cheap, dear = self.limits
        own = self._by_day(price, rows) if None in self.limits else ""
        if price <= cheap if cheap is not None else own == "cheap":
            return "cheap"
        if price >= dear if dear is not None else own == "dear":
            return "dear"
        return "normal"

    @staticmethod
    def _by_day(price: float, rows: list[float]) -> str:
        # Er dagen næsten flad, er ingen tid rigtig billig
        if max(rows) - min(rows) < 0.1 * max(abs(sum(rows) / len(rows)), 0.01):
            return "normal"
        below = sum(p < price for p in rows) / len(rows)
        same = sum(p == price for p in rows) / len(rows)
        middle = below + same / 2
        return "cheap" if middle < 1 / 3 else "dear" if middle > 2 / 3 else "normal"

    def starts(
        self,
        now: datetime,
        shape: list[float],
        zone: tzinfo,
        ready: int | None = None,
        quiet: tuple[int, int] | None = None,
        until: datetime | None = None,
    ) -> list[tuple[datetime, float]]:
        """Alle mulige starter og deres pris, kvarter for kvarter.

        ready = færdig senest klokken (minutter efter midnat).
        quiet = (fra, til) i minutter efter midnat, hvor maskinen ikke må køre.
        until = et bestemt tidspunkt, den skal være færdig."""
        if self.end is None or not shape:
            return []
        length = QUARTER * len(shape)
        start = ceil(now)
        limit = self.end if until is None else min(self.end, until)
        if ready is not None:
            local = now.astimezone(zone)
            day = local.date()
            last = moment(day, ready, zone)
            # Kan den ikke nå det i dag, er det i morgen, der menes
            if last < start + length:
                last = moment(day + timedelta(days=1), ready, zone)
            limit = min(limit, last)
        found, tight = [], []
        while start + length <= limit:
            if not (quiet and _clash(start, length, quiet, zone)):
                cost = self.cost(start, shape)
                if cost is not None:
                    (tight if self.crowded(start, shape) else found).append((start, cost))
            start += QUARTER
        return found or tight  # er der ikke plads, er det bedre end slet ikke at køre

    def best(
        self, now: datetime, shape: list[float], *rules: Any, **more: Any
    ) -> dict[str, Any] | None:
        """Den billigste start, og den tidligste, når flere koster det samme.

        Skal CO₂ tælle med, er det kun blandt de tider, hvor den kendes."""
        found, rows = None, self.starts(now, shape, *rules, **more)
        if self.green:
            known = [(s, c, g) for s, c in rows if (g := self.grams(s, shape)) is not None]
            if self.green == "green":
                known.sort(key=lambda r: (round(r[2], 1), round(r[1], 4)))
            else:
                known.sort(key=lambda r: round(r[1] + r[2] / 1000 * KILO, 4))
            rows = [known[0][:2]] if known else rows
        for row in rows:
            if found is None or row[1] < found[1] - 1e-9:
                found = row
        if found is None:
            return None
        return {"start": found[0], "end": found[0] + QUARTER * len(shape), "cost": found[1]}


def within(minute: int, first: int, last: int) -> bool:
    """Ligger minuttet mellem de to klokkeslæt? De må gerne gå hen over midnat."""
    return first <= minute < last if first < last else minute >= first or minute < last


def floor(when: datetime) -> datetime:
    """Ned til kvarterets begyndelse."""
    when = when.astimezone(UTC)
    return when.replace(minute=when.minute // 15 * 15, second=0, microsecond=0)


def ceil(when: datetime) -> datetime:
    """Op til næste hele kvarter."""
    when = when.astimezone(UTC)
    past = timedelta(minutes=when.minute % 15, seconds=when.second, microseconds=when.microsecond)
    return when + (QUARTER - past if past else past)


def moment(day: Any, minutes: int, zone: tzinfo) -> datetime:
    local = datetime(day.year, day.month, day.day, minutes // 60, minutes % 60, tzinfo=zone)
    return local.astimezone(UTC)


def _clash(start: datetime, length: timedelta, quiet: tuple[int, int], zone: tzinfo) -> bool:
    """Kører den på noget tidspunkt i de stille timer?"""
    first, last = quiet
    while length > timedelta(0):
        local = start.astimezone(zone)
        minute = local.hour * 60 + local.minute
        # De stille timer kan også begynde midt i kvarteret
        if within(minute, first, last) or (first - minute) % 1440 < 15:
            return True
        start += QUARTER
        length -= QUARTER
    return False

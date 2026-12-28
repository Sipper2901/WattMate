"""Maskinerne: hvad de bruger, hvornår de kører, og hvad det koster. Kender ikke HA."""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Mapping
from copy import deepcopy
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any

from . import danish
from .prices import QUARTER, Prices, within

MAX_MACHINES, MAX_RUNS = 100, 200
ROW_ID = re.compile(r"^[0-9a-f]{12}$")
# slags -> (timer, kWh, minutter uden forbrug, før den er færdig). Det er typiske tal.
KINDS: dict[str, tuple[float, float, int]] = {
    "washer": (2.5, 0.8, 10),
    "dryer": (2.5, 1.8, 10),
    "dishwasher": (3, 0.9, 30),
    "car": (5, 40, 15),
    "water": (3, 5, 15),
    "heater": (3, 4.5, 15),
    "pool": (4, 4, 15),
    "printer3d": (6, 0.8, 15),
    "oven": (1, 1, 20),
    "battery": (3, 6, 15),
    "other": (1, 1, 10),
}
STARTERS = ("switch", "input_boolean", "script", "button", "input_button")
SETTINGS: dict[str, Any] = {
    "price": "", "tomorrow": "", "vat": 0.0, "extra": 0.0, "tariffs": [], "deal": None,
    "phones": [], "morning": None,
}  # fmt: skip
LATE = timedelta(minutes=30)  # er en plan mere forsinket, starter den ikke af sig selv
GAP = timedelta(minutes=5)  # længere tid mellem to målinger af watt bliver ikke gættet
# Maskiner, der bruger nogenlunde det samme hver gang, så et spring er værd at sige
STEADY = ("washer", "dryer", "dishwasher")
ODD = 1.3  # så meget mere end det normale er for meget
ODD_RUNS, ODD_BEFORE = 3, 8  # så mange kørsler i træk, og så mange før dem at sammenligne med
TOP = 50_000  # watt. Et større tal er en fejl i måleren


class BookError(ValueError):
    """Noget er ikke skrevet rigtigt. Teksten er en nøgle, skærmen oversætter."""


def _text(value: Any, size: int = 80) -> str:
    return " ".join(str(value or "").split())[:size]


def _number(value: Any, low: float, top: float) -> float | None:
    if value in (None, ""):
        return None
    try:
        number = float(str(value).replace(",", "."))
    except ValueError as err:
        raise BookError("number") from err
    if not math.isfinite(number) or not low <= number <= top:
        raise BookError("number")
    return round(number, 4)


def _clock(value: Any) -> int | None:
    """ "22:30" til minutter efter midnat"""
    if value in (None, ""):
        return None
    try:
        hour, minute = (int(x) for x in str(value).split(":")[:2])
    except ValueError as err:
        raise BookError("time") from err
    if not (0 <= hour < 24 and 0 <= minute < 60):
        raise BookError("time")
    return hour * 60 + minute


def _tariff(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Nettarif i bestemte timer. Ens start og slut er hele døgnet."""
    first, last = _clock(raw.get("from")), _clock(raw.get("to"))
    price = _number(raw.get("price"), -100, 100)
    if first is None or last is None or price is None:
        raise BookError("tariff")
    season = raw.get("season") if raw.get("season") in ("winter", "summer") else ""
    return {"from": first, "to": last, "price": price, "season": season}


def _time_text(minutes: int | None) -> str | None:
    return None if minutes is None else f"{minutes // 60:02}:{minutes % 60:02}"


def _run(raw: Mapping[str, Any]) -> dict[str, Any]:
    """En kørsel fra en backup."""
    start, end = (datetime.fromisoformat(raw[k]) for k in ("start", "end"))
    if not (ROW_ID.match(raw["id"]) and start.tzinfo and end.tzinfo and start < end):
        raise BookError("backup")
    kwh = _number(raw["kwh"], 0, 1_000_000)
    if kwh is None or raw["kind"] not in KINDS:
        raise BookError("backup")
    row = {
        "id": raw["id"],
        "machine": _text(raw["machine"]),
        "name": _text(raw["name"]),
        "kind": raw["kind"],
        "start": _iso(start),
        "end": _iso(end),
        "kwh": kwh,
        "cost": _number(raw["cost"], -1e6, 1e6),
        "usual": _number(raw["usual"], -1e6, 1e6),
        "measured": bool(raw["measured"]),
    }
    if row["measured"]:
        row["shape"] = [_number(x, 0, 1000) or 0.0 for x in raw["shape"][:400]] or [kwh]
    return row


def _deal(raw: Any) -> dict[str, Any] | None:
    """Ens elaftale: netselskab, og aftalen hos elselskabet."""
    if not raw:
        return None
    supplier, product = str(raw["supplier"]), str(raw.get("product") or "")
    if not danish.ROW.match(supplier) or (product and not danish.ROW.match(product)):
        raise BookError("invalid")
    return {
        "supplier": supplier,
        "supplier_name": _text(raw.get("supplier_name")),
        "product": product,
        "name": _text(raw.get("name"), 160),
        "own": _number(raw.get("own"), 0, 100),  # egen fast pris pr. kWh med moms
        "extra": _number(raw.get("extra"), -100, 100) or 0.0,  # eget tillæg, uden for listen
        "monthly": _number(raw.get("monthly"), 0, 10_000) or 0.0,
    }


def _iso(when: datetime) -> str:
    return when.astimezone(UTC).isoformat()


def flat(hours: float, kwh: float) -> list[float]:
    """Et jævnt forbrug delt ud på kvarter."""
    quarters = max(hours * 4, 0.01)
    count = math.ceil(quarters - 1e-9)
    return [kwh * min(1, quarters - i) / quarters for i in range(count)]


def _middle(rows: list[float]) -> float:
    return sorted(rows)[len(rows) // 2]


class Book:
    """Al data som almindelige ordbøger, så den kan gemmes direkte."""

    def __init__(self, data: Mapping[str, Any] | None = None) -> None:
        data = deepcopy(dict(data or {}))
        self.machines: dict[str, dict[str, Any]] = data.get("machines") or {}
        self.runs: list[dict[str, Any]] = data.get("runs") or []
        self.settings: dict[str, Any] = {**SETTINGS, **(data.get("settings") or {})}
        for key, machine in self.machines.items():
            machine.setdefault("watch", machine["kind"] in STEADY)
            machine.setdefault("odd", None)
            machine.setdefault("calm", None)
            if not machine.get("total"):  # fra før der blev talt: begynd med det, der huskes
                rows = [r for r in self.runs if r["machine"] == key]
                machine["total"] = {"runs": 0, "hours": 0.0}
                for row in rows:
                    self._tally(row, 1)

    def dump(self) -> dict[str, Any]:
        return {"machines": self.machines, "runs": self.runs, "settings": self.settings}

    # --- backup ----------------------------------------------------------------------------

    @classmethod
    def restore(cls, data: Any) -> Book:
        """En bog fra en fil, man selv har valgt. Alt bliver tjekket, som var det skrevet ind.

        Planer kommer ikke med, for de kan være forældede, og de kan tænde noget."""
        try:
            raw, book = cls(data), cls()
            for key, machine in raw.machines.items():
                quiet = machine["quiet"] or [None, None]
                row = {
                    **machine,
                    "id": "",
                    "ready": _time_text(machine["ready"]),
                    "quiet_from": _time_text(quiet[0]),
                    "quiet_to": _time_text(quiet[1]),
                }
                if not ROW_ID.match(key):
                    raise BookError("backup")
                new = book.machines[key] = book.machines.pop(book.save_machine(row))
                new["total"] = {
                    "runs": int(_number(machine["total"]["runs"], 0, 1e7) or 0),
                    "hours": _number(machine["total"]["hours"], 0, 1e7) or 0.0,
                }
            book.runs = [_run(r) for r in raw.runs[-MAX_RUNS:]]
            tariffs = [
                {**t, "from": _time_text(t["from"]), "to": _time_text(t["to"])}
                for t in raw.settings["tariffs"]
            ]
            book.set_settings({**raw.settings, "tariffs": tariffs})
        except (AttributeError, IndexError, KeyError, TypeError, ValueError) as err:
            raise BookError("backup") from err
        return book

    def add_missing(self, other: Book) -> None:
        """Tag det med fra en backup, som ikke er her i forvejen. Intet bliver ændret."""
        machines = {k: m for k, m in other.machines.items() if k not in self.machines}
        if len(self.machines) + len(machines) > MAX_MACHINES:
            raise BookError("full")
        self.machines = {**self.machines, **machines}
        known = {r["id"] for r in self.runs}
        runs = [*self.runs, *(r for r in other.runs if r["id"] not in known)]
        self.runs = sorted(runs, key=lambda r: r["start"])[-MAX_RUNS:]

    def full_price(self, raw: float, when: datetime, zone: tzinfo) -> float:
        """Den rå pris med moms, eget tillæg og den nettarif, der gælder på tidspunktet."""
        local, settings = when.astimezone(zone), self.settings
        if settings["price"] == danish.SOURCE:  # her er alt lagt til i forvejen
            return raw + (settings["deal"] or {}).get("extra", 0)
        price = raw * (1 + settings["vat"] / 100) + settings["extra"]
        season = "summer" if 4 <= local.month <= 9 else "winter"
        minute = local.hour * 60 + local.minute
        for row in settings["tariffs"]:
            if row["season"] in ("", season) and within(minute, row["from"], row["to"]):
                price += row["price"]
        return price

    def machine(self, key: str) -> dict[str, Any]:
        if key not in self.machines:
            raise BookError("gone")
        return self.machines[key]

    def save_machine(self, raw: Mapping[str, Any]) -> str:
        key = str(raw.get("id") or "")
        old = self.machine(key) if key else {}
        if not key and len(self.machines) >= MAX_MACHINES:
            raise BookError("full")
        kind = raw.get("kind") if raw.get("kind") in KINDS else "other"
        usual = KINDS[kind]
        name = _text(raw.get("name"))
        if not name:
            raise BookError("name")
        meter = _text(raw.get("meter"), 255)
        starter = _text(raw.get("starter"), 255)
        if starter and starter.split(".")[0] not in STARTERS:
            raise BookError("starter")
        first, last = _clock(raw.get("quiet_from")), _clock(raw.get("quiet_to"))
        if (first is None) != (last is None) or (first is not None and first == last):
            raise BookError("quiet")
        row = {
            "name": name,
            "kind": kind,
            "hours": _number(raw.get("hours"), 0.25, 24) or usual[0],
            "kwh": _number(raw.get("kwh"), 0.01, 200) or usual[1],
            "meter": meter,
            "watts": _number(raw.get("watts"), 1, 5000) or 10,
            "pause": int(_number(raw.get("pause"), 1, 180) or usual[2]),
            "ready": _clock(raw.get("ready")),
            "quiet": [first, last] if first is not None else None,
            "starter": starter,
            "tell": bool(raw.get("tell")),
            "watch": bool(raw.get("watch", old.get("watch", kind in STEADY))),
            "odd": old.get("odd") if meter == old.get("meter") else None,
            "calm": old.get("calm"),
            "total": old.get("total") or {"runs": 0, "hours": 0.0},
            "plan": old.get("plan"),
            "run": old.get("run") if meter == old.get("meter") else None,
            "last": old.get("last") if meter == old.get("meter") else None,
        }
        if row["plan"] and not starter:
            row["plan"] = {**row["plan"], "auto": False}
        if not row["watch"]:
            row["odd"] = None
        key = key or uuid.uuid4().hex[:12]
        self.machines[key] = row
        return key

    def remove_machine(self, key: str) -> None:
        """Kørslerne bliver, så besparelsen stadig passer."""
        self.machine(key)
        del self.machines[key]

    # --- hvad den bruger -------------------------------------------------------------------

    def usual(self, key: str) -> dict[str, Any]:
        """Et typisk forbrug: den midterste af de seneste fem målte kørsler, ellers ens skøn."""
        machine = self.machine(key)
        rows = [r for r in self.runs if r["machine"] == key and r["measured"]][-5:]
        if not rows or not machine["meter"]:
            shape = flat(machine["hours"], machine["kwh"])
            return {
                "hours": machine["hours"], "kwh": machine["kwh"], "shape": shape, "measured": 0,
            }  # fmt: skip
        row = sorted(rows, key=lambda r: r["kwh"])[len(rows) // 2]
        hours = (datetime.fromisoformat(row["end"]) - datetime.fromisoformat(row["start"])) / (
            timedelta(hours=1)
        )
        return {
            "hours": round(hours, 2), "kwh": row["kwh"], "shape": row["shape"],
            "measured": len(rows),
        }  # fmt: skip

    def best(self, key: str, prices: Prices, now: datetime, zone: tzinfo) -> dict[str, Any] | None:
        machine = self.machine(key)
        quiet = tuple(machine["quiet"]) if machine["quiet"] else None
        shape = self.usual(key)["shape"]
        return prices.best(now, shape, zone, machine["ready"], quiet)

    # --- planer ----------------------------------------------------------------------------

    def plan(self, key: str, start: datetime, auto: bool, now: datetime) -> None:
        machine = self.machine(key)
        if not now - timedelta(minutes=1) <= start <= now + timedelta(days=3):
            raise BookError("time")
        if auto and not machine["starter"]:
            raise BookError("starter")
        machine["plan"] = {"start": _iso(start), "auto": auto}

    def cancel(self, key: str) -> None:
        self.machine(key)["plan"] = None

    def due(self, now: datetime) -> list[tuple[str, bool, bool]]:
        """Planer, der er nået til: (maskine, skal startes af sig selv, for sent)."""
        found = []
        for key, machine in self.machines.items():
            if plan := machine["plan"]:
                late = now - datetime.fromisoformat(plan["start"])
                if late >= timedelta(0):
                    machine["plan"] = None
                    found.append((key, plan["auto"], late > LATE))
        return found

    # --- kørsler ---------------------------------------------------------------------------

    def started(self, key: str, prices: Prices, now: datetime, zone: tzinfo) -> None:
        """En maskine uden måler er sat i gang. Tallene er et skøn."""
        machine = self.machine(key)
        if machine["meter"]:
            raise BookError("meter")
        usual = self.usual(key)
        average = prices.average(now, zone)
        cost = prices.cost(now, usual["shape"])
        machine["plan"] = None
        self._add(
            {
                "machine": key, "name": machine["name"], "kind": machine["kind"],
                "start": _iso(now), "end": _iso(now + timedelta(hours=usual["hours"])),
                "kwh": usual["kwh"], "cost": cost, "measured": False,
                "usual": None if average is None else average * usual["kwh"],
            }
        )  # fmt: skip

    def _add(self, run: dict[str, Any]) -> dict[str, Any]:
        run = {"id": uuid.uuid4().hex[:12], **run}
        for field in ("kwh", "cost", "usual"):
            if run[field] is not None:
                run[field] = round(run[field], 4)
        self.runs = [*self.runs, run][-MAX_RUNS:]
        self._tally(run, 1)
        return run

    def _tally(self, run: Mapping[str, Any], sign: int) -> None:
        """Hvor meget maskinen har kørt i alt. Tallet bliver, også når gamle kørsler ryger ud."""
        if (machine := self.machines.get(run["machine"])) is None:
            return
        time = datetime.fromisoformat(run["end"]) - datetime.fromisoformat(run["start"])
        total = machine["total"]
        machine["total"] = {
            "runs": max(0, total["runs"] + sign),
            "hours": round(max(0.0, total["hours"] + sign * (time / timedelta(hours=1))), 2),
        }

    # --- bruger den pludselig mere? --------------------------------------------------------

    def check(self, key: str, now: datetime) -> dict[str, Any] | None:
        """Bruger maskinen klart mere end før, flere gange i træk? Svarer kun, når det er nyt.

        Et enkelt varmt program er ikke en fejl, så alle de seneste kørsler skal ligge over."""
        machine = self.machine(key)
        if not machine["watch"] or not machine["meter"]:
            return None
        rows = [
            r["kwh"]
            for r in self.runs
            if r["machine"] == key
            and r["measured"]
            and (not machine["calm"] or r["start"] > machine["calm"])
        ]
        last = rows[-ODD_RUNS:]
        # Er det allerede set, bliver der sammenlignet med det, der var normalt dengang
        usual = machine["odd"]["usual"] if machine["odd"] else None
        if usual is None:
            if len(rows) < ODD_BEFORE + ODD_RUNS:
                return None
            usual = _middle(rows[-30 - ODD_RUNS : -ODD_RUNS])
        if len(last) < ODD_RUNS or usual <= 0 or min(last) < usual * ODD:
            if machine["odd"] and last and last[-1] < usual * ODD:
                machine["odd"] = None  # det gik over igen
            return None
        new = machine["odd"] is None
        machine["odd"] = {
            "since": machine["odd"]["since"] if machine["odd"] else _iso(now),
            "usual": round(usual, 3),
            "more": round((_middle(last) / usual - 1) * 100),
        }
        return machine["odd"] if new else None

    def calm(self, key: str, now: datetime) -> None:
        """Det er i orden. Fra nu af er det nye forbrug det normale."""
        self.machine(key).update(odd=None, calm=_iso(now))

    def remove_run(self, run_id: str) -> None:
        run = next((r for r in self.runs if r["id"] == run_id), None)
        if run is None:
            raise BookError("gone")
        self._tally(run, -1)
        self.runs = [r for r in self.runs if r["id"] != run_id]

    def measure(
        self, key: str, value: float | None, total: bool, prices: Prices, now: datetime
    ) -> str | None:
        """En måling: watt lige nu, eller målerens samlede kWh. Svarer "start", når den går i gang.

        Kaldes, når måleren ændrer sig, og hvert minut."""
        machine = self.machine(key)
        last, watts, used = machine["last"], None, 0.0
        machine["last"] = {"at": _iso(now), "value": value}
        if value is None:
            if total and last:  # en tæller husker selv, så den gamle stand gælder stadig
                machine["last"] = last
            return None
        if last is None or last["value"] is None:
            return self._active(machine, now, value, 0, prices) if not total else None
        time = (now - datetime.fromisoformat(last["at"])) / timedelta(hours=1)
        if total:
            used = value - last["value"]
            if used < 0:
                used = value  # tælleren er begyndt forfra
            if used == 0:
                machine["last"] = last  # tiden siden den sidste ændring er den, der tæller
                return None
            watts = used / max(time, 1 / 3600) * 1000
            if watts > TOP:
                return None
            return self._active(machine, now, watts, used, prices)
        if time <= GAP / timedelta(hours=1) and 0 <= last["value"] <= TOP:
            used = last["value"] / 1000 * time
        return self._active(machine, now, value, used, prices)

    def _active(
        self,
        machine: dict[str, Any],
        now: datetime,
        watts: float,
        used: float,
        prices: Prices,
    ) -> str | None:
        run, on = machine["run"], machine["watts"] <= watts <= TOP
        if run is None and not on:
            return None
        news = None
        if run is None:
            run = machine["run"] = {
                "start": _iso(now),
                "kwh": 0.0,
                "cost": 0.0,
                "shape": [],
            }
            news = "start"
        if used:
            price = prices.at(now)
            run["kwh"] += used
            known = price is not None and run["cost"] is not None
            run["cost"] = run["cost"] + used * price if known else None
            i = int((now - datetime.fromisoformat(run["start"])) / QUARTER)
            run["shape"] += [0.0] * (i + 1 - len(run["shape"]))
            run["shape"][i] += used
        if on:
            run["seen"] = _iso(now)
        return news

    def finished(self, key: str, prices: Prices, now: datetime, zone: tzinfo) -> Any:
        """Er maskinen blevet færdig? Svarer med kørslen, hvis den var lang nok til at tælle."""
        machine = self.machine(key)
        run = machine["run"]
        if run is None:
            return None
        start, seen = (datetime.fromisoformat(run[k]) for k in ("start", "seen"))
        if now - seen < timedelta(minutes=machine["pause"]):
            return None
        machine["run"] = None
        if seen - start < timedelta(minutes=2) or run["kwh"] < 0.02:
            return None
        average = prices.average(start, zone)
        count = math.ceil((seen - start) / QUARTER)
        shape = run["shape"][: max(count, 1)] or [run["kwh"]]
        return self._add(
            {
                "machine": key, "name": machine["name"], "kind": machine["kind"],
                "start": _iso(start), "end": _iso(seen), "kwh": run["kwh"], "cost": run["cost"],
                "measured": True, "usual": None if average is None else average * run["kwh"],
                "shape": [round(x, 4) for x in shape],
            }
        )  # fmt: skip

    # --- indstillinger og tal --------------------------------------------------------------

    def set_settings(self, raw: Mapping[str, Any]) -> None:
        new = dict(self.settings)
        if "phones" in raw:
            if not isinstance(raw["phones"], list):
                raise BookError("invalid")
            new["phones"] = [str(p)[:100] for p in raw["phones"]][:20]
        for name in ("price", "tomorrow"):
            if name in raw:
                new[name] = _text(raw[name], 255)
        if "extra" in raw:
            new["extra"] = _number(raw["extra"], -100, 100) or 0.0
        if "vat" in raw:
            new["vat"] = _number(raw["vat"], 0, 100) or 0.0
        if "tariffs" in raw:
            rows = raw["tariffs"]
            if not isinstance(rows, list) or len(rows) > 12:
                raise BookError("invalid")
            new["tariffs"] = [_tariff(row) for row in rows]
        if "deal" in raw:
            new["deal"] = _deal(raw["deal"])
        if "morning" in raw:
            hour = _number(raw["morning"], 0, 23)
            new["morning"] = None if hour is None else int(hour)
        self.settings = new

    def month(self, now: datetime, zone: tzinfo) -> dict[str, Any]:
        """Denne måned: brugt, og sparet mod dagens gennemsnit. Målt og skønnet hver for sig."""
        local = now.astimezone(zone)
        out = {"kwh": 0.0, "cost": 0.0, "measured": 0.0, "guessed": 0.0, "runs": 0}
        for run in self.runs:
            start = datetime.fromisoformat(run["start"]).astimezone(zone)
            if (start.year, start.month) != (local.year, local.month):
                continue
            out["runs"] += 1
            out["kwh"] += run["kwh"]
            if run["cost"] is not None:
                out["cost"] += run["cost"]
                if run["usual"] is not None:
                    kind = "measured" if run["measured"] else "guessed"
                    out[kind] += run["usual"] - run["cost"]
        return {k: round(v, 2) for k, v in out.items()}

    def public(self, prices: Prices, now: datetime, zone: tzinfo) -> dict[str, Any]:
        """Til skærmen, med alt det regnet ud, som den skal vise."""
        machines = []
        for key, machine in self.machines.items():
            usual = self.usual(key)
            best = self.best(key, prices, now, zone)
            cost = prices.cost(now, usual["shape"])
            planned = machine["plan"] and prices.cost(
                datetime.fromisoformat(machine["plan"]["start"]), usual["shape"]
            )
            run = machine["run"]
            machines.append(
                {
                    **{k: v for k, v in machine.items() if k not in ("last", "run", "calm")},
                    "id": key,
                    "usual": {k: v for k, v in usual.items() if k != "shape"},
                    "best": best
                    and {
                        "start": _iso(best["start"]),
                        "end": _iso(best["end"]),
                        "cost": round(best["cost"], 4),
                    },
                    "now": None if cost is None else round(cost, 4),
                    "planned": None if planned is None else round(planned, 4),
                    "run": run and {k: run[k] for k in ("start", "kwh", "cost")},
                }
            )
        price = prices.at(now)
        hour = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
        hours = []
        while prices.end and hour < prices.end:
            rows = [p for i in range(4) if (p := prices.at(hour + QUARTER * i)) is not None]
            if rows:
                price_then = sum(rows) / len(rows)
                hours.append(
                    {
                        "start": _iso(hour),
                        "price": round(price_then, 4),
                        "level": prices.level(hour, zone, price_then) or "normal",
                    }
                )
            hour += timedelta(hours=1)
        return {
            "machines": sorted(machines, key=lambda m: m["name"].casefold()),
            "runs": [
                {k: v for k, v in r.items() if k != "shape"} for r in reversed(self.runs[-60:])
            ],
            "settings": self.settings,
            "month": self.month(now, zone),
            "price": None if price is None else round(price, 4),
            "level": prices.level(now, zone),
            "hours": hours,
            "now": _iso(now),
        }

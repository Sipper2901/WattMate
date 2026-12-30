"""Maskinerne: hvad de bruger, hvornår de kører, og hvad det koster. Kender ikke HA."""

from __future__ import annotations

import math
import re
import uuid
from collections.abc import Mapping
from copy import deepcopy
from datetime import UTC, date, datetime, timedelta, tzinfo
from typing import Any

from . import bid, danish, drive
from .const import FLOWS
from .cost import WAYS
from .prices import QUARTER, Prices, ceil, floor, moment, within

MAX_MACHINES, MAX_RUNS = 100, 200
MAX_SHAPE = 2000  # kvarterer, der huskes af en kørsel. Det er tre uger
LONG = timedelta(days=366)  # noget, der er tændt altid, er ikke en kørsel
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
APPLIANCE = "home_connect:"  # en maskine fra Home Connect, efterfulgt af enhedens id
DEVICE = re.compile(r"^home_connect:[0-9a-zA-Z_-]{1,64}$")
COLOR = re.compile(r"^#[0-9a-f]{6}$")
PROGRAM = re.compile(r"^[a-z0-9_]{1,120}$")
AHEAD = timedelta(hours=23)  # så langt frem kan maskinens egen forsinkede start altid nå
_DISH = "dishcare_dishwasher_program_"
# program -> (timer, kWh). Typiske tal, til maskinen har kørt og vist sine egne
PROGRAMS = {
    f"{_DISH}{k}": v
    for k, v in {
        "intensiv_70": (2.25, 1.3), "intensiv_45": (2, 0.9), "intensiv_power": (2.25, 1.4),
        "eco_50": (3.75, 0.75), "auto_1": (1.5, 0.8), "auto_2": (2.5, 1.0), "auto_3": (2.5, 1.3),
        "auto_half_load": (2, 0.8), "quick_45": (0.5, 0.7), "quick_65": (1, 1.1),
        "kurz_60": (1.5, 1.1), "super_60": (1.5, 1.1), "normal_65": (2, 1.1),
        "normal_45": (1.5, 0.8), "glas_40": (1.5, 0.8), "glass_care": (1.5, 0.8),
        "night_wash": (4, 1.0), "pre_rinse": (0.25, 0.05), "machine_care": (2.25, 1.3),
    }.items()
}  # fmt: skip
# Andre programmer kendes på ord i navnet: (ord, timer, kWh). Den første, der passer, gælder
WORDS: dict[str, tuple[tuple[str, float, float], ...]] = {
    "dishwasher": (
        (r"rinse|skyl", 0.25, 0.05), (r"eco|øko|efficient", 3.75, 0.75),
        (r"quick|kurz|kort|hurtig|speed|express|\b1 ?h\b", 1, 1.0),
        (r"inten|power|gryde|pots|maximum|care$|7[05]", 2.25, 1.3),
        (r"nat|night|stille|silen", 4, 1.0), (r"glas|skån|delicate|4[05]", 1.5, 0.8),
        (r"auto|sensor", 2.5, 1.0), (r"normal|daily|daglig|mix|6[05]", 2, 1.1),
    ),
    "washer": (
        (r"wash and dry|vask og tør", 5, 3.5),
        (r"spin|centrifug|rinse|skyl|drain|udpump", 0.4, 0.1), (r"eco|øko", 3.25, 0.6),
        (r"super|quick|kort|hurtig|speed|express|\b15\b", 0.6, 0.3),
        (r"9[05]|hygie|drum|tromle", 2.5, 1.9), (r"60", 2.25, 1.1),
        (r"wool|uld|silk|silke|delicate|fin|sensitiv|kold|cold|20", 0.9, 0.25),
        (r"40|cotton|bomuld|towel|håndkl", 2.25, 0.7), (r"30|mix|easy|synt|sport", 1.5, 0.45),
    ),
    "dryer": (
        (r"cold|kold", 0.5, 0.1), (r"wool|uld|basket", 0.25, 0.15),
        (r"super|quick|kort|hurtig|express|\b15\b", 0.75, 0.7),
        (r"towel|håndkl|hygie|bed|senge|down|dun|pillow", 2.75, 2.0),
        (r"synt|easy|mix|skjort|shirt|sport|outdoor|delicate", 1.25, 0.9),
        (r"eco|øko|cotton|bomuld|skab", 2.75, 1.6),
    ),
}  # fmt: skip
ECO = re.compile(r"eco|øko")
LABEL = {"dishwasher": 0.75, "washer": 0.6, "dryer": 1.6}  # kWh på Eco i tallene herover
PERIODS = ("today", "day", "week", "month", "quarter", "half", "year")
EACH = PERIODS
MINE = re.compile(r"^sensor\.[a-z0-9_]{1,200}\Z")
STATISTIC = re.compile(r"^[a-z0-9_]+[.:][a-z0-9_]+$")
SETTINGS: dict[str, Any] = {
    "price": "", "tomorrow": "", "vat": 0.0, "extra": 0.0, "tariffs": [], "deal": None,
    "phones": [], "morning": None, "house": "", "voice": True,
    "solar": True, "sell": 0.0, "base": 300.0,  # egen sol, og hvad huset altid bruger i watt
    "fees": 0.0,  # faste beløb pr. måned ud over elaftalens, fx netselskabets abonnement
    "budget": 0.0,  # så meget må strømmen koste om måneden, før der bliver sagt til
    "limit": 0.0,  # så mange kW må der højst bruges på én gang
    "cheap_to": None, "dear_from": None,  # egne grænser i kr. pr. kWh. None = efter dagen
    "live": [],  # enheder, man selv har slået til eller fra på siden Live: {"id", "name", "show"}
    "meters": [],  # enheder på siden med forbrug: {"id", "name", "show"}
    "periods_house": list(PERIODS), "periods_each": ["day", "week", "month"],
    "flows": [],  # vand og varme: {"id", "kind", "name", "show", "price", "fee", "night",
    # "watch", "drain", "source", "budget"}
    "green": "",  # hvad der er den bedste tid: "" = billigst, "mix" = begge dele, "green" = CO₂
    "outdoor": "",  # temperaturen ude. "" = find den selv, "-" = ingen
    "left": True,  # sig til, når noget ser ud til at være glemt tændt
    "grow": True,  # sig til, når der bliver brugt mere hele døgnet
    "free": True, "free_to": None,  # sig til, når prisen er under så meget. None = appens grænse
    "things": [],  # egne ting til "Hvad koster det?": {"id", "name", "watts", "minutes", "litres",
    # "hot"}
    "hot": "", "hot_price": None,  # hvad der varmer vandet, og prisen pr. kWh varme (se cost.py)
    "battery": None,  # husbatteriet: {"size", "power", "loss", "keep", "wear", "sensor"}
    "colors": [],  # egne farver til billig, mellem og dyr. Tom = appens
}  # fmt: skip
LATE = timedelta(minutes=30)  # er en plan mere forsinket, starter den ikke af sig selv
DEAF = timedelta(hours=6)  # så længe ventes der på en måler, der ikke svarer, før en kørsel slutter
GAP = timedelta(minutes=5)  # længere tid mellem to målinger af watt bliver ikke gættet
# Maskiner, der bruger nogenlunde det samme hver gang, så et spring er værd at sige
STEADY = ("washer", "dryer", "dishwasher")
ODD = 1.3  # så meget mere end det normale er for meget
ODD_RUNS, ODD_BEFORE = 3, 8  # så mange kørsler i træk, og så mange før dem at sammenligne med
LOSS = 0.9  # så meget af strømmen når frem til bilens batteri
TOP = 50_000  # watt. Et større tal er en fejl i måleren


CHOOSERS = ("select", "input_select")
TRIGGERS = ("binary_sensor", "switch", "input_boolean", "button", "input_button")
DAY = (7 * 60, 21 * 60)  # den daglige besked kommer kun, når folk er vågne


class BookError(ValueError):
    """Noget er ikke skrevet rigtigt. Teksten er en nøgle, skærmen oversætter."""


def _text(value: Any, size: int = 80) -> str:
    return " ".join(str(value or "").split())[:size].strip()


def _entity(value: Any, domains: tuple[str, ...]) -> str:
    entity = _text(value, 255)
    if entity and entity.split(".")[0] not in domains:
        raise BookError("invalid")
    return entity


DOTS = re.compile(r"[1-9]\d{0,2}(?:\.\d{3})+(?:,\d+)?")
COMMAS = re.compile(r"[1-9]\d{0,2}(?:,\d{3})+(?:\.\d+)?")


def _plain(value: Any) -> Any:
    """Beløb, som folk skriver dem: "1.500", "1.250,50", "1,500" og "1,250.50" med tusinder."""
    if not isinstance(value, str):
        return value
    found = "".join(value.split())
    if COMMAS.fullmatch(found):
        return found.replace(",", "")
    return found.replace(".", "") if DOTS.fullmatch(found) else found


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


def clock(value: Any) -> int | None:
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
    first, last = clock(raw.get("from")), clock(raw.get("to"))
    price = _number(raw.get("price"), -100, 100)
    if first is None or last is None or price is None:
        raise BookError("tariff")
    season = raw.get("season") if raw.get("season") in ("winter", "summer") else ""
    return {"from": first, "to": last, "price": price, "season": season}


def _days(raw: Any) -> list[int | None]:
    """Hvornår bilen skal køre, mandag til søndag. Et tal er minutter efter midnat."""
    rows = raw if isinstance(raw, list) else []
    if len(rows) not in (0, 7):
        raise BookError("invalid")
    return [clock(_time_text(x) if isinstance(x, int) else x) for x in rows] or [None] * 7


def _thing(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Noget, man selv vil kende prisen på."""
    if not (name := _text(raw.get("name"))):
        raise BookError("name")
    ident = str(raw.get("id") or "")
    return {
        "id": ident if ROW_ID.match(ident) else uuid.uuid4().hex[:12],
        "name": name,
        "watts": _number(_plain(raw.get("watts")), 0, 50_000) or 0.0,
        "minutes": _number(_plain(raw.get("minutes")), 0, 10_000) or 0.0,
        "litres": _number(_plain(raw.get("litres")), 0, 100_000) or 0.0,
        "hot": raw.get("hot") is True,
    }


def _time_text(minutes: int | None) -> str | None:
    return None if minutes is None else f"{minutes // 60:02}:{minutes % 60:02}"


def _run(raw: Mapping[str, Any]) -> dict[str, Any]:
    """En kørsel fra en backup."""
    start, end = (datetime.fromisoformat(raw[k]) for k in ("start", "end"))
    if not (ROW_ID.match(raw["id"]) and start.tzinfo and end.tzinfo and start < end):
        raise BookError("backup")
    # En kørsel på tusind år ville fylde hele hukommelsen med kvarterer
    if start.year < 2000 or end.year > 2100 or end - start > LONG:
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
        row["shape"] = [_number(x, 0, 1_000_000) or 0.0 for x in raw["shape"][:MAX_SHAPE]] or [kwh]
    if PROGRAM.match(str(raw.get("program") or "")):
        row["program"] = raw["program"]
        if "timed" in raw:
            row["timed"] = bool(raw["timed"])
    return row


def _meter(raw: Mapping[str, Any]) -> dict[str, Any]:
    if not STATISTIC.match(str(raw["id"])):
        raise BookError("invalid")
    return {"id": raw["id"], "name": _text(raw.get("name")), "show": raw.get("show") is not False}


def _source(raw: Any, price: float | None) -> dict[str, Any] | None:
    """Hvor vandprisen er fra. Har man selv rettet prisen, bliver den ikke fulgt længere."""
    if not raw or price is None:
        return None
    if not danish.UUID.match(str(raw["id"])):
        raise BookError("invalid")
    known = _number(raw["price"], 0, 1000)
    if known is None or abs(known - price) > 0.0001:
        return None
    return {
        "id": str(raw["id"]).lower(),
        "name": _text(raw["name"], 120),
        "area": _text(raw.get("area"), 120),
        "price": known,
        "fee": _number(_plain(raw.get("fee")), 0, 100_000) or 0.0,
    }


def _flow(raw: Mapping[str, Any]) -> dict[str, Any]:
    """En måler af vand eller varme. price er pr. m³ eller kWh, og fee er det faste beløb pr. år.
    drain er spildevand pr. m³ oven i prisen, og source er adressen, prisen er slået op på.
    budget = så meget må den koste om måneden, før der bliver sagt til.
    night = sig til om løbende vand, og watch = sig til om et usædvanligt stort forbrug."""
    if raw["kind"] not in FLOWS:
        raise BookError("invalid")
    row = {**_meter(raw), "kind": raw["kind"], "price": _number(raw.get("price"), 0, 10_000)}
    row |= {
        "fee": _number(_plain(raw.get("fee")), 0, 100_000),
        "watch": raw.get("watch") is not False,
    }
    row["budget"] = _number(_plain(raw.get("budget")), 0, 100_000) or 0.0
    water = raw["kind"] == "water"
    row["drain"] = _number(raw.get("drain"), 0, 10_000) if water else None
    row["source"] = _source(raw.get("source"), row["price"]) if water else None
    return {**row, "night": water and raw.get("night") is not False}


def estimate(machine: Mapping[str, Any], program: str) -> tuple[float, float]:
    """(timer, kWh) for et program, der ikke er målt. Maskinens energimærke retter tallene til."""
    kind, own = machine["kind"], (machine["hours"], machine["kwh"])
    name = program.split("_program_")[-1].replace("_", " ").casefold()
    found = PROGRAMS.get(program) or next(
        (row[1:] for row in WORDS.get(kind, ()) if name and re.search(row[0], name)), None
    )
    if found is None:
        return own
    hours, kwh = found
    eco, sheet = ECO.search(name), machine["sheet"] or {}
    if eco and sheet.get("hours"):
        hours = sheet["hours"]
    if kind in LABEL and (real := machine["label"] / 100 or sheet.get("kwh")):
        change = real / LABEL[kind] - 1
        # Tallet gælder Eco. De varme programmer følger kun halvt med
        kwh *= 1 + (change if eco else change / 2)
    return hours, round(max(kwh, 0.01), 2)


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


def _pausable(starter: str) -> bool:
    """Kan den både tændes og slukkes? En knap eller et script kan kun sætte noget i gang."""
    return starter.split(".")[0] in ("switch", "input_boolean")


def _iso(when: datetime) -> str:
    return when.astimezone(UTC).isoformat()


def flat(hours: float, kwh: float) -> list[float]:
    """Et jævnt forbrug delt ud på kvarter."""
    quarters = max(hours * 4, 0.01)
    count = math.ceil(quarters - 1e-9)
    return [kwh * min(1, quarters - i) / quarters for i in range(count)]


def _pair(quiet: list[int] | None) -> tuple[int, int] | None:
    return (quiet[0], quiet[1]) if quiet else None


def _battery(raw: Any) -> dict[str, Any] | None:
    """Uden en størrelse er der ikke noget batteri."""
    size = _number((raw or {}).get("size"), 0, 200)
    if not size:
        return None
    row = {"size": size, "power": _number(raw.get("power"), 0.1, 100) or round(size / 3, 1)}
    for name, top, usual in (("loss", 50, 10.0), ("keep", 90, 10.0), ("wear", 20, 0.0)):
        value = _number(raw.get(name), 0, top)
        row[name] = usual if value is None else value
    row["sensor"] = _text(raw.get("sensor"), 255)
    return row


def _hours(run: Mapping[str, Any]) -> float:
    time = datetime.fromisoformat(run["end"]) - datetime.fromisoformat(run["start"])
    return time / timedelta(hours=1)


def _middle(rows: list[float]) -> float:
    return sorted(rows)[len(rows) // 2]


class Book:
    """Al data som almindelige ordbøger, så den kan gemmes direkte."""

    def __init__(self, data: Mapping[str, Any] | None = None, zone: tzinfo = UTC) -> None:
        data = deepcopy(dict(data or {}))
        self.zone = zone  # måneder følger uret derhjemme
        self.machines: dict[str, dict[str, Any]] = data.get("machines") or {}
        self.runs: list[dict[str, Any]] = data.get("runs") or []
        self.settings: dict[str, Any] = {**SETTINGS, **(data.get("settings") or {})}
        self.paused = bool(data.get("paused"))  # vi er på rejse, så intet starter af sig selv
        # Net og afgifter, som de var fra en bestemt dag (se bid.py)
        self.rates: list[list[Any]] = data.get("rates") or []
        self.news = str(data.get("news") or "")  # den dag, der sidst er sagt nye tariffer om
        # Vand, der løber om natten: {måler: {"since", "told", "litres"}}
        self.leaks: dict[str, dict[str, Any]] = data.get("leaks") or {}
        # Sparet pr. måned: {"2026-12": [målt, skønnet]}. Tallene bliver, når kørsler ryger ud
        self.saved: dict[str, list[float]] = data.get("saved") or {}
        if "saved" not in data:
            for run in self.runs:
                self._save(run, 1)
        self.free = str(data.get("free") or "")  # slutningen af den, der er sagt til om
        self.big = str(data.get("big") or "")  # dagen, der sidst er sagt til om et stort forbrug
        # Regningen, der sidst er sagt til om: måneden, og om det var et skøn ("2026-12 about")
        self.over = str(data.get("over") or "")
        # Det samme for vand og varme: {måleren: "2026-12 about"}
        self.overs: dict[str, str] = data.get("overs") or {}
        # Det, der er sagt til om, som bruger mere hele døgnet: {måleren: [watt, dagen]}
        self.grown: dict[str, list[Any]] = data.get("grown") or {}
        # Det, der er sagt til om, som er glemt tændt: {måleren: hvornår den begyndte}
        self.left: dict[str, float] = data.get("left") or {}
        self.charges: dict[str, dict[str, Any]] = {}  # bilernes ladeplaner. Gemmes ikke
        self.goals: dict[str, float] = {}  # målet for næste tur, når den har sit eget
        self.levels: dict[str, float] = {}  # bilens batteri lige nu i procent. Gemmes ikke
        for key, machine in self.machines.items():
            for name, empty in (
                ("battery", ""),
                ("size", 0.0),
                ("power", 0.0),
                ("target", 80.0),
                ("label", 0.0),
                ("sheet", None),
                ("smart", False),
                ("split", True),
                ("tour", None),
                ("drive", None),
            ):
                machine.setdefault(name, empty)
            machine.setdefault("days", [None] * 7)
            machine.setdefault("charging", False)
            machine.setdefault("watch", machine["kind"] in STEADY)
            machine.setdefault("odd", None)
            machine.setdefault("calm", None)
            machine.setdefault("program", "")
            machine.setdefault("cycle", None)
            for name, empty in (
                ("chooser", ""),
                ("trigger", ""),
                ("auto", False),
                ("daily", False),
            ):
                machine.setdefault(name, empty)
            machine.setdefault("told", None)
            if not machine.get("total"):  # fra før der blev talt: begynd med det, der huskes
                rows = [r for r in self.runs if r["machine"] == key]
                machine["total"] = {"runs": 0, "hours": 0.0}
                for row in rows:
                    self._tally(row, 1)

    def dump(self) -> dict[str, Any]:
        return {
            "machines": self.machines,
            "runs": self.runs,
            "settings": self.settings,
            "saved": self.saved,
            "paused": self.paused,
            "rates": self.rates,
            "news": self.news,
            "leaks": self.leaks,
            "free": self.free,
            "big": self.big,
            "over": self.over,
            "overs": self.overs,
            "grown": self.grown,
            "left": self.left,
        }

    # --- backup ----------------------------------------------------------------------------

    @classmethod
    def restore(cls, data: Any, zone: tzinfo = UTC) -> Book:
        """En bog fra en fil, man selv har valgt. Alt bliver tjekket, som var det skrevet ind.

        Planer kommer ikke med, for de kan være forældede, og de kan tænde noget."""
        try:
            raw, book = cls(data, zone), cls(zone=zone)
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
                if calm := machine["calm"]:
                    new["calm"] = _iso(datetime.fromisoformat(calm))
                new["total"] = {
                    "runs": int(_number(machine["total"]["runs"], 0, 1e7) or 0),
                    "hours": _number(machine["total"]["hours"], 0, 1e7) or 0.0,
                }
            book.runs = [_run(r) for r in raw.runs[-MAX_RUNS:]]
            for month, row in raw.saved.items():
                if re.fullmatch(r"\d{4}-\d\d", month):
                    book.saved[month] = [_number(row[i], -1e6, 1e6) or 0.0 for i in (0, 1)]
            book.rates = bid.read(raw.rates)
            tariffs = [
                {**t, "from": _time_text(t["from"]), "to": _time_text(t["to"])}
                for t in raw.settings["tariffs"]
            ]
            book.set_settings({**raw.settings, "tariffs": tariffs})
        except (AttributeError, LookupError, OverflowError, TypeError, ValueError) as err:
            raise BookError("backup") from err
        return book

    def go_on(self, old: Book) -> None:
        """Bogen er hentet fra en backup, men det, der kører, er nu og ikke dengang."""
        self.paused = old.paused
        # Det, der allerede er sagt til om, skal ikke siges igen
        self.rates = old.rates or self.rates
        self.news, self.free, self.big = old.news, old.free, old.big
        self.over, self.overs, self.grown = old.over, old.overs, old.grown
        self.left = old.left
        quiet = {f["id"] for f in self.settings["flows"] if not f["night"]}
        self.leaks = {k: row for k, row in old.leaks.items() if k not in quiet}
        for key, machine in self.machines.items():
            if (now := old.machines.get(key)) is None:
                continue
            if machine["meter"] == now["meter"]:
                machine["run"], machine["last"] = now["run"], now["last"]
                machine["calm"] = now["calm"] or machine["calm"]
                machine["odd"] = now["odd"] if machine["watch"] else None
            if machine["starter"] == now["starter"]:
                machine["plan"], machine["cycle"] = now["plan"], now["cycle"]
                machine["tour"], machine["drive"] = now["tour"], now["drive"]
                machine["charging"] = now["charging"]  # ellers stopper bilen ikke ved målet
            machine["told"] = now["told"]

    def add_missing(self, other: Book) -> None:
        """Tag det med fra en backup, som ikke er her i forvejen. Intet bliver ændret."""
        machines = {k: m for k, m in other.machines.items() if k not in self.machines}
        if len(self.machines) + len(machines) > MAX_MACHINES:
            raise BookError("full")
        self.machines = {**self.machines, **machines}
        known = {r["id"] for r in self.runs}
        runs = [*self.runs, *(r for r in other.runs if r["id"] not in known)]
        self.runs = sorted(runs, key=lambda r: r["start"])[-MAX_RUNS:]
        self.saved = {**other.saved, **self.saved}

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
        if starter and starter.split(".")[0] not in STARTERS and not DEVICE.match(starter):
            raise BookError("starter")
        program = str(raw.get("program") or "")
        own = starter.startswith(APPLIANCE)
        # Andre mærker kan have en liste med programmer, og noget, der siger, at den er fyldt
        chooser, trigger = (
            "" if own or not starter else _entity(raw.get(name), domains)
            for name, domains in (("chooser", CHOOSERS), ("trigger", TRIGGERS))
        )
        program = _text(program, 120) if chooser or (own and PROGRAM.match(program)) else ""
        same = starter == old.get("starter")
        first, last = clock(raw.get("quiet_from")), clock(raw.get("quiet_to"))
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
            "ready": clock(raw.get("ready")),
            "quiet": [first, last] if first is not None else None,
            "starter": starter,
            "program": program,
            "chooser": chooser,
            "trigger": trigger,
            "auto": bool(raw.get("auto") and (own or trigger)),
            "daily": bool(raw.get("daily")),
            "battery": _entity(raw.get("battery"), ("sensor", "number", "input_number")),
            "size": _number(raw.get("size"), 0, 300) or 0.0,  # bilens batteri i kWh
            "power": _number(raw.get("power"), 0, 50) or 0.0,  # laderens kW
            "target": _number(raw.get("target"), 10, 100) or 80.0,
            "label": _number(raw.get("label"), 0, 1000) or 0.0,  # kWh pr. 100 gange, fra mærket
            "sheet": old.get("sheet") if same and kind == old.get("kind") else None,
            # Hvornår bilen skal køre, og om WattMate selv skal lade den til da
            "days": _days(raw.get("days")) if kind == "car" else [None] * 7,
            "smart": raw.get("smart") is True and kind == "car" and _pausable(starter),
            "split": raw.get("split") is not False,
            "tour": old.get("tour") if kind == "car" else None,
            "drive": old.get("drive") if same else None,
            "charging": bool(old.get("charging")) and same,
            "told": old.get("told"),
            "cycle": old.get("cycle") if same else None,
            "tell": bool(raw.get("tell")),
            "watch": bool(raw.get("watch", old.get("watch", kind in STEADY))),
            "odd": old.get("odd") if meter == old.get("meter") else None,
            "calm": old.get("calm"),
            "total": old.get("total") or {"runs": 0, "hours": 0.0},
            "plan": old.get("plan"),
            "run": old.get("run") if meter == old.get("meter") else None,
            "last": old.get("last") if meter == old.get("meter") else None,
        }
        if row["plan"] and not same:
            if row["plan"].get("own"):  # planen lå i den maskine, der er valgt fra
                row["plan"] = None
            else:
                row["plan"] = {**row["plan"], "program": "", "auto": bool(starter)}
        if not row["watch"]:
            row["odd"] = None
        key = key or uuid.uuid4().hex[:12]
        self.machines[key] = row
        return key

    def favourite(self, key: str, program: str) -> None:
        """Det program, der altid bruges. Tomt = det, der står på maskinen."""
        machine = self.machine(key)
        own = machine["starter"].startswith(APPLIANCE) and PROGRAM.match(program)
        if program and not machine["chooser"] and not own:
            raise BookError("starter")
        machine["program"] = _text(program, 120)

    def save_sheet(self, key: str, model: str, found: Mapping[str, float]) -> None:
        """Forbruget på Eco fra producentens datablad for netop den model."""
        self.machine(key)["sheet"] = {"model": model, **found}

    def remove_machine(self, key: str) -> None:
        """Kørslerne bliver, så besparelsen stadig passer."""
        self.machine(key)
        del self.machines[key]

    # --- hvad den bruger -------------------------------------------------------------------

    def usual(self, key: str, program: str = "") -> dict[str, Any]:
        """Et typisk forbrug: den midterste af de seneste fem målte kørsler, ellers ens skøn.

        Har maskinen programmer, er det kun kørsler med det samme program, der tæller."""
        machine = self.machine(key)
        if (need := self.need(key)) is not None:
            hours = max(need / (machine["power"] or 11), 0.25)
            return {
                "hours": round(hours, 2),
                "kwh": need,
                "shape": flat(hours, need),
                "measured": 0,
            }
        program = program or machine["program"]
        mine = [r for r in self.runs if r["machine"] == key]
        if program:
            mine = [r for r in mine if r.get("program") == program]
        rows = [r for r in mine if r["measured"]][-5:]
        if not rows or not machine["meter"]:
            hours, kwh = estimate(machine, program)
            if timed := [r for r in mine if r.get("timed")][-5:]:  # tiden kendes, forbruget ikke
                hours = round(_middle([_hours(r) for r in timed]), 2) or hours
            return {"hours": hours, "kwh": kwh, "shape": flat(hours, kwh), "measured": 0}
        row = sorted(rows, key=lambda r: r["kwh"])[len(rows) // 2]
        return {
            "hours": round(_hours(row), 2), "kwh": row["kwh"], "shape": row["shape"],
            "measured": len(rows),
        }  # fmt: skip

    def need(self, key: str) -> float | None:
        """Så mange kWh mangler bilen for at nå sit mål. None = det vides ikke."""
        machine, level = self.machine(key), self.levels.get(key)
        if machine["kind"] != "car" or not machine["battery"] or not machine["size"]:
            return None
        if level is None:
            return None
        return round(max(machine["size"] * (self.goal(key) - level) / 100 / LOSS, 0.1), 2)

    # --- elbilen ---------------------------------------------------------------------------

    def goal(self, key: str) -> float:
        """Så fuld skal bilen være. En enkelt tur kan have sit eget mål."""
        return self.goals.get(key) or float(self.machine(key)["target"])

    def leaves(self, key: str, now: datetime, zone: tzinfo) -> datetime | None:
        """Næste gang, bilen skal køre. Uden en ugeplan er det maskinens "færdig senest"."""
        machine = self.machine(key)
        if machine["kind"] != "car":
            return None
        days = machine["days"]
        if machine["ready"] is not None and not any(d is not None for d in days):
            days = [machine["ready"]] * 7
        return drive.departure(days, machine["tour"], now, zone)

    def _limit(self, key: str, now: datetime, zone: tzinfo, length: timedelta) -> datetime | None:
        """Næste tur, som det kan nås at lade til i ét stykke."""
        leaves = self.leaves(key, now, zone)
        if leaves and leaves < ceil(now) + length:
            leaves = self.leaves(key, leaves, zone)
        return leaves

    def set_tour(self, key: str, raw: Mapping[str, Any], now: datetime, zone: tzinfo) -> None:
        """En dag, der er anderledes end ugeplanen. Uden et klokkeslæt bliver bilen hjemme."""
        machine = self.machine(key)
        if machine["kind"] != "car":
            raise BookError("invalid")
        if not raw.get("day"):
            machine["tour"] = None
            return
        try:
            day = date.fromisoformat(str(raw["day"]))
        except ValueError as err:
            raise BookError("time") from err
        at, today = clock(raw.get("at")), now.astimezone(zone).date()
        if not today <= day <= today + timedelta(days=7):
            raise BookError("time")
        if at is not None and moment(day, at, zone) <= now:
            raise BookError("time")
        target = _number(raw.get("target"), 10, 100)
        machine["tour"] = {"day": day.isoformat(), "at": at, "target": target}

    def charge(self, key: str, prices: Prices, now: datetime, zone: tzinfo) -> None:
        """Læg ladeplanen til næste tur, og husk, hvor meget bilen har fået til den."""
        machine = self.machine(key)
        if (tour := machine["tour"]) and (
            drive.expired(tour, now.astimezone(zone).date())
            or (tour["at"] is not None
                and moment(date.fromisoformat(tour["day"]), tour["at"], zone) <= now)
        ):  # fmt: skip
            machine["tour"] = None
        until, tour = self.leaves(key, now, zone), machine["tour"] or {}
        self.goals.pop(key, None)
        if (
            until
            and tour.get("target")
            and until.astimezone(zone).date().isoformat() == tour["day"]
        ):
            self.goals[key] = tour["target"]
        if not machine["smart"] or until is None:
            self.charges.pop(key, None)
            return
        state = machine["drive"]
        if state is None or (state["for"] and datetime.fromisoformat(state["for"]) <= now):
            on = bool(state and state["on"])
            begun = state["begun"] if state else None
            state = {"used": 0.0, "on": on, "begun": begun, "told": False, "rush": False}
        machine["drive"] = state = {**state, "for": _iso(until)}
        level = self.levels.get(key)
        if level is not None and machine["size"]:
            left = machine["size"] * (self.goal(key) - level) / 100 / LOSS
        else:  # hvor fuld den er, vides ikke, så den får det, den plejer
            left = machine["kwh"] - state["used"]
        self.charges[key] = drive.plan(
            self.beside(key, prices, now), now, until, max(left, 0.0),
            machine["power"] or drive.CHARGER, zone, machine["split"], state["rush"],
            _pair(machine["quiet"]),
        )  # fmt: skip

    def charging(
        self, key: str, on: bool, prices: Prices, now: datetime, zone: tzinfo
    ) -> dict[str, Any] | None:
        """Laderen er lige tændt eller slukket. Svarer med kørslen, når den ikke har en måler."""
        machine = self.machine(key)
        state, begun = machine["drive"], (machine["drive"] or {}).get("begun")
        if state is None:
            return None
        machine["charging"] = on
        machine["drive"] = {**state, "on": on, "begun": _iso(now) if on else None}
        if on or not begun:
            return None
        return self._charged(key, datetime.fromisoformat(begun), prices, now, zone)

    def charged(self, key: str, time: timedelta) -> None:
        """Bilen har ladet lidt mere. Bruges, når dens batteri ikke kan ses."""
        machine = self.machine(key)
        if (state := machine["drive"]) and state["on"]:
            more = (machine["power"] or drive.CHARGER) * (time / timedelta(hours=1))
            state["used"] = round(state["used"] + more, 3)

    def _charged(
        self, key: str, start: datetime, prices: Prices, now: datetime, zone: tzinfo
    ) -> dict[str, Any] | None:
        machine, hours = self.machine(key), (now - start) / timedelta(hours=1)
        if machine["meter"] or not 0.02 < hours < 48:
            return None
        kwh = (machine["power"] or drive.CHARGER) * hours
        average = prices.average(start, zone)
        return self._add(
            {
                "machine": key, "name": machine["name"], "kind": machine["kind"],
                "start": _iso(start), "end": _iso(now), "kwh": kwh, "measured": False,
                "cost": prices.cost(start, flat(hours, kwh)),
                "usual": None if average is None else average * kwh,
            }
        )  # fmt: skip

    def beside(self, key: str, prices: Prices, now: datetime) -> Prices:
        """Priserne, som de er for denne maskine, når de andres planer har taget deres.

        De andre apps (key er tom) spørger efter den billigste tid, også når vi vælger grønt."""
        limit, green = self.settings["limit"], self.settings["green"] if key else ""
        if not limit and not prices.sun:
            return prices.beside({}, 0, green) if green else prices
        busy: dict[datetime, float] = {}
        for other, machine in self.machines.items():
            plan, run, cycle = machine["plan"], machine["run"], machine["cycle"]
            if other == key:
                continue
            if found := self.charges.get(other):
                for slot, kwh in found["slots"].items():
                    if slot + QUARTER > now:
                        busy[slot] = busy.get(slot, 0) + kwh
                continue
            if run or (cycle and not cycle.get("done")):
                start = datetime.fromisoformat((run or cycle)["start"])
                shape = self.usual(other, (cycle or {}).get("program") or "")["shape"]
            elif plan:
                start = datetime.fromisoformat(plan["start"])
                shape = self.usual(other, plan.get("program", ""))["shape"]
            else:
                continue
            for i, kwh in enumerate(shape):
                slot = floor(start + QUARTER * i)
                if slot + QUARTER > now:
                    busy[slot] = busy.get(slot, 0) + kwh
        return prices.beside(busy, limit, green)

    def best(
        self,
        key: str,
        prices: Prices,
        now: datetime,
        zone: tzinfo,
        program: str = "",
        ready: int | None = -1,
    ) -> dict[str, Any] | None:
        """Den bedste start. ready = -1 er maskinens egen grænse, og None er ingen."""
        return self.beside(key, prices, now).best(now, *self._rules(key, now, zone, program, ready))

    def starts(
        self,
        key: str,
        prices: Prices,
        now: datetime,
        zone: tzinfo,
        program: str = "",
        ready: int | None = -1,
    ) -> list[tuple[datetime, float]]:
        """Alle starter, man kan vælge, og hvad de koster."""
        return self.beside(key, prices, now).starts(
            now, *self._rules(key, now, zone, program, ready)
        )

    def _rules(
        self, key: str, now: datetime, zone: tzinfo, program: str, ready: int | None
    ) -> tuple[Any, ...]:
        machine = self.machine(key)
        quiet = _pair(machine["quiet"])
        shape = self.usual(key, program)["shape"]
        until = None
        if machine["starter"].startswith(APPLIANCE):
            until = now + AHEAD + QUARTER * len(shape)
        if ready == -1 and (leaves := self._limit(key, now, zone, QUARTER * len(shape))):
            return shape, zone, None, quiet, min(leaves, until or leaves)
        ready = machine["ready"] if ready == -1 else ready
        return shape, zone, ready, quiet, until

    def tip(self, key: str, prices: Prices, now: datetime, zone: tzinfo) -> datetime | None:
        """Er det lige nu, maskinen skal startes i dag? Svarer med, hvornår den er færdig.

        Siger det én gang om dagen, og kun hvis der er noget at spare."""
        machine, local = self.machine(key), now.astimezone(zone)
        today = local.date().isoformat()
        minute = local.hour * 60 + local.minute
        idle = not (machine["run"] or machine["plan"])
        if (
            self.paused
            or machine["smart"]
            or not machine["daily"]
            or not idle
            or machine["told"] == today
        ):
            return None
        if not DAY[0] <= minute < DAY[1] or any(
            r["machine"] == key
            and datetime.fromisoformat(r["start"]).astimezone(zone).date() == local.date()
            for r in self.runs
        ):
            return None
        shape = self.usual(key)["shape"]
        first = now.replace(second=0, microsecond=0)
        last = first + timedelta(minutes=DAY[1] - minute) + QUARTER * len(shape)
        if leaves := self._limit(key, now, zone, QUARTER * len(shape)):
            last = min(last, leaves)
        mine = self.beside(key, prices, now)
        best = mine.best(first, shape, zone, machine["ready"], _pair(machine["quiet"]), last)
        if best is None or best["start"] - first >= QUARTER:
            return None
        machine["told"] = today
        return best["end"] if mine.varies(now, zone) else None  # det samme hele dagen

    # --- planer ----------------------------------------------------------------------------

    def plan(
        self,
        key: str,
        start: datetime,
        auto: bool,
        now: datetime,
        program: str = "",
        own: bool = False,
    ) -> None:
        """own = maskinen venter selv, så den starter, også hvis Home Assistant er slukket."""
        machine = self.machine(key)
        if not now - timedelta(minutes=1) <= start <= now + timedelta(days=3):
            raise BookError("time")
        if auto and not machine["starter"]:
            raise BookError("starter")
        machine["plan"] = {"start": _iso(start), "auto": auto}
        if program:
            machine["plan"]["program"] = program
        if own:
            machine["plan"]["own"] = True

    def cancel(self, key: str) -> None:
        self.machine(key)["plan"] = None

    def due(self, now: datetime) -> list[tuple[str, bool, bool]]:
        """Planer, der er nået til: (maskine, skal startes af sig selv, for sent)."""
        found = []
        for key, machine in self.machines.items():
            if plan := machine["plan"]:
                late = now - datetime.fromisoformat(plan["start"])
                if plan.get("own"):
                    if late > LATE:
                        machine["plan"] = None
                elif late >= timedelta(0):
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

    def cycle(
        self,
        key: str,
        old: str | None,
        new: str,
        program: str,
        prices: Prices,
        now: datetime,
        zone: tzinfo,
    ) -> dict[str, Any] | None:
        """En maskine, der selv fortæller, hvad den laver. Svarer med kørslen, når den er færdig.

        old er None, når det ikke vides, hvad den lavede før, fx lige efter en genstart."""
        machine = self.machine(key)
        plan, cycle = machine["plan"], machine["cycle"]
        if new == "run":
            machine["plan"] = None
            if old == "pause" or (old is None and cycle and not cycle.get("done")):
                return None
            machine["cycle"] = {
                "start": _iso(now), "program": program, "whole": old is not None,
            }  # fmt: skip
        elif new in ("ready", "inactive", "finished", "error", "aborting"):
            if plan and plan.get("own"):  # annulleret på selve maskinen
                machine["plan"] = None
            if new == "finished" and cycle and not cycle.get("done"):
                machine["cycle"] = {**cycle, "done": True}
                start = datetime.fromisoformat(cycle["start"])
                if not machine["meter"] and timedelta(0) < now - start < timedelta(days=1):
                    return self._timed(key, start, now, prices, zone)
            elif cycle and not cycle.get("done") and old is not None:
                machine["cycle"] = None  # stoppet undervejs
        return None

    def _timed(
        self, key: str, start: datetime, end: datetime, prices: Prices, zone: tzinfo
    ) -> dict[str, Any]:
        """Tiden er rigtig, og forbruget er et skøn."""
        machine, cycle = self.machine(key), self.machine(key)["cycle"]
        kwh = self.usual(key, cycle["program"])["kwh"]
        average = prices.average(start, zone)
        run = {
            "machine": key, "name": machine["name"], "kind": machine["kind"],
            "start": _iso(start), "end": _iso(end), "kwh": kwh, "measured": False,
            "cost": prices.cost(start, flat((end - start) / timedelta(hours=1), kwh)),
            "usual": None if average is None else average * kwh,
        }  # fmt: skip
        if cycle["program"]:
            run.update(program=cycle["program"], timed=cycle["whole"])
        return self._add(run)

    def _add(self, run: dict[str, Any]) -> dict[str, Any]:
        run = {"id": uuid.uuid4().hex[:12], **run}
        for field in ("kwh", "cost", "usual"):
            if run[field] is not None:
                run[field] = round(run[field], 4)
        self.runs = [*self.runs, run][-MAX_RUNS:]
        self._tally(run, 1)
        self._save(run, 1)
        return run

    def _save(self, run: Mapping[str, Any], sign: int) -> None:
        """Læg det til, der er sparet mod dagens gennemsnit."""
        if run["cost"] is None or run["usual"] is None:
            return
        start = datetime.fromisoformat(run["start"]).astimezone(self.zone)
        row = self.saved.setdefault(f"{start:%Y-%m}", [0.0, 0.0])
        i = 0 if run["measured"] else 1
        row[i] = round(row[i] + sign * (run["usual"] - run["cost"]), 4)

    def _tally(self, run: Mapping[str, Any], sign: int) -> None:
        """Hvor meget maskinen har kørt i alt. Tallet bliver, også når gamle kørsler ryger ud."""
        if (machine := self.machines.get(run["machine"])) is None:
            return
        total = machine["total"]
        machine["total"] = {
            "runs": max(0, total["runs"] + sign),
            "hours": round(max(0.0, total["hours"] + sign * _hours(run)), 2),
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

    def more_always(self, found: Mapping[str, tuple[str, float, float]], today: date) -> list[str]:
        """De målere, der skal siges til om. Det samme bliver kun sagt igen, når det er vokset."""
        # Efter fem uger er det, der blev sagt til om, selv blevet det, der sammenlignes med
        old = (today - timedelta(days=35)).isoformat()
        self.grown = {k: row for k, row in self.grown.items() if row[1] > old}
        new = [
            k for k, (_, watts, before) in found.items()
            if k not in self.grown
            or watts - self.grown[k][0] >= max(30, (self.grown[k][0] - before) / 2)
        ]  # fmt: skip
        self.grown |= {k: [found[k][1], today.isoformat()] for k in new}
        return new

    def too_much(self, bill: Mapping[str, Any] | None, flow: str = "") -> tuple[str, float] | None:
        """("over" eller "about", beløbet), når regningen er for høj. Kun nyt bliver sagt.
        flow er måleren af vand eller varme. Uden den er det strømmen.

        Et skøn siges én gang om måneden, og én gang til, når pengene er brugt."""
        budget, said = self.settings["budget"], self.over
        if flow:
            rows = (f.get("budget") for f in self.settings["flows"] if f["id"] == flow)
            budget, said = next(rows, 0), self.overs.get(flow, "")
        if not budget or not bill:
            return None
        spent = (bill["now"]["cost"] or 0) + bill["fees"]
        kind, cost = "over", spent
        if spent <= budget:
            kind, cost = "about", (bill["about"] or {"sum": 0})["sum"]
        told = [f"{bill['month']} over", f"{bill['month']} {kind}"]
        if cost <= budget or said in told:
            return None
        if flow:
            self.overs[flow] = told[1]
        else:
            self.over = told[1]
        return kind, cost

    def leak(self, key: str, litres: float, today: date) -> bool:
        """Vand, der løb hele natten, eller 0. Skal det siges? Bliver det ved, så hver uge."""
        if not litres:
            self.leaks.pop(key, None)
            return False
        old = self.leaks.get(key) or {"since": today.isoformat(), "told": ""}
        tell = not old["told"] or (today - date.fromisoformat(old["told"])).days >= 7
        told = today.isoformat() if tell else old["told"]
        self.leaks[key] = {"since": old["since"], "told": told, "litres": round(litres)}
        return tell

    def remove_run(self, run_id: str) -> None:
        run = next((r for r in self.runs if r["id"] == run_id), None)
        if run is None:
            raise BookError("gone")
        self._tally(run, -1)
        self._save(run, -1)
        self.runs = [r for r in self.runs if r["id"] != run_id]

    def measure(
        self, key: str, value: float | None, total: bool, prices: Prices, now: datetime
    ) -> str | None:
        """En måling: watt lige nu, eller målerens samlede kWh. Svarer "start", når den går i gang.

        Kaldes, når måleren ændrer sig, og hvert minut."""
        machine = self.machine(key)
        last, watts, used = machine["last"], None, 0.0
        machine["last"] = {"at": _iso(now), "value": value}
        if run := machine["run"]:  # hvor længe måleren har været væk
            run["deaf"] = None if value is not None else run.get("deaf") or _iso(now)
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
        if 0 <= time <= GAP / timedelta(hours=1) and 0 <= last["value"] <= TOP:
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
            price = prices.live(now, watts)
            run["kwh"] += used
            known = price is not None and run["cost"] is not None
            run["cost"] = run["cost"] + used * price if known else None
            # Uret kan være stillet tilbage, og noget, der altid er tændt, må ikke fylde uden ende
            i = int((now - datetime.fromisoformat(run["start"])) / QUARTER)
            i = min(max(i, 0), MAX_SHAPE - 1)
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
        deaf = run.get("deaf")  # måleren svarer ikke, så ingen ved, om den stadig kører
        if deaf and now - datetime.fromisoformat(deaf) < DEAF:
            return None
        machine["run"] = None
        if not timedelta(minutes=2) <= seen - start <= LONG or run["kwh"] < 0.02:
            return None
        average, cycle = prices.average(start, zone), machine["cycle"]
        near = cycle and abs(datetime.fromisoformat(cycle["start"]) - start) < timedelta(hours=1)
        program = {"program": cycle["program"]} if near and cycle["program"] else {}
        count = math.ceil((seen - start) / QUARTER)
        shape = run["shape"][: min(max(count, 1), MAX_SHAPE)] or [run["kwh"]]
        return self._add(
            {
                "machine": key, "name": machine["name"], "kind": machine["kind"],
                "start": _iso(start), "end": _iso(seen), "kwh": run["kwh"], "cost": run["cost"],
                "measured": True, "usual": None if average is None else average * run["kwh"],
                "shape": [round(x, 4) for x in shape], **program,
            }
        )  # fmt: skip

    # --- indstillinger og tal --------------------------------------------------------------

    def set_settings(self, raw: Mapping[str, Any]) -> None:
        new = dict(self.settings)
        if "phones" in raw:
            if not isinstance(raw["phones"], list):
                raise BookError("invalid")
            new["phones"] = [str(p)[:100] for p in raw["phones"]][:20]
        if "house" in raw:  # "-" betyder, at husets forbrug ikke skal vises
            house = _text(raw["house"], 255)
            if house not in ("", "-") and not house.startswith("sensor."):
                raise BookError("invalid")
            new["house"] = house
        if "outdoor" in raw:
            outside = _text(raw["outdoor"], 255)
            if outside not in ("", "-") and not MINE.match(outside):
                raise BookError("invalid")
            new["outdoor"] = outside
        for name in ("price", "tomorrow"):
            if name in raw:
                new[name] = _text(raw[name], 255)
        if "extra" in raw:
            new["extra"] = _number(raw["extra"], -100, 100) or 0.0
        if "vat" in raw:
            new["vat"] = _number(raw["vat"], 0, 100) or 0.0
        for name in ("voice", "solar", "free", "grow", "left"):
            if name in raw:
                new[name] = raw[name] is True
        tops = {"sell": 100, "base": 20_000, "limit": 100, "fees": 10_000, "budget": 100_000}
        for name, top in tops.items():
            if name in raw:
                value = _plain(raw[name]) if name == "budget" else raw[name]
                new[name] = _number(value, 0, top) or 0.0
        if new["budget"] != self.settings["budget"]:
            self.over = ""  # en ny grænse er en ny besked værd
        if "battery" in raw:
            new["battery"] = _battery(raw["battery"])
        for name in ("cheap_to", "dear_from", "free_to"):
            if name in raw:
                new[name] = _number(raw[name], -100, 100)
        if None not in (new["cheap_to"], new["dear_from"]) and new["cheap_to"] >= new["dear_from"]:
            raise BookError("limits")
        if "colors" in raw:
            colors = [str(c).lower() for c in raw["colors"] or []]
            if len(colors) not in (0, 3) or not all(COLOR.match(c) for c in colors):
                raise BookError("invalid")
            new["colors"] = colors
        for name in ("periods_house", "periods_each"):
            if name in raw:
                if not isinstance(raw[name], list):
                    raise BookError("invalid")
                new[name] = [p for p in PERIODS if p in raw[name]]
        if "meters" in raw:
            if not isinstance(raw["meters"], list) or len(raw["meters"]) > 60:
                raise BookError("invalid")
            new["meters"] = list({m["id"]: m for m in map(_meter, raw["meters"])}.values())
        if "live" in raw:
            if not isinstance(raw["live"], list) or len(raw["live"]) > 300:
                raise BookError("invalid")
            new["live"] = list({m["id"]: m for m in map(_meter, raw["live"])}.values())
        if "flows" in raw:
            if not isinstance(raw["flows"], list) or len(raw["flows"]) > 30:
                raise BookError("invalid")
            new["flows"] = list({f["id"]: f for f in map(_flow, raw["flows"])}.values())
            limits = {f["id"]: f["budget"] for f in new["flows"]}
            for row in self.settings["flows"]:
                if limits.get(row["id"]) != row.get("budget"):
                    self.overs.pop(row["id"], None)
            watched = {f["id"] for f in new["flows"] if f["night"]}
            for row in (*self.settings["flows"], *new["flows"]):
                if row["id"] not in watched:
                    self.leaks.pop(row["id"], None)
        if "things" in raw:
            if not isinstance(raw["things"], list) or len(raw["things"]) > 40:
                raise BookError("full")
            new["things"] = [_thing(row) for row in raw["things"]]
        if "hot" in raw:
            if raw["hot"] not in WAYS:
                raise BookError("invalid")
            new["hot"] = raw["hot"]
        if "hot_price" in raw:
            new["hot_price"] = _number(raw["hot_price"], 0, 100)
        if "green" in raw:
            if raw["green"] not in ("", "mix", "green"):
                raise BookError("invalid")
            new["green"] = raw["green"]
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

    def charge_view(self, key: str) -> dict[str, Any] | None:
        found, machine = self.charges.get(key), self.machine(key)
        if found is None or (state := machine["drive"]) is None:
            return None
        names = ("kwh", "now", "cost", "direct", "short", "guess")
        parts = [
            {"start": _iso(p["start"]), "end": _iso(p["end"]), "kwh": round(p["kwh"], 1)}
            for p in found["parts"]
        ]
        reach = None
        if (level := self.levels.get(key)) is not None and machine["size"]:
            reach = round(self.goal(key) - found["short"] * LOSS / machine["size"] * 100)
            reach = max(reach, round(level))
        return {
            **{k: found[k] for k in names}, "until": _iso(found["until"]), "parts": parts,
            "goal": self.goal(key), "reach": reach, "on": state["on"], "rush": state["rush"],
        }  # fmt: skip

    def public(self, prices: Prices, now: datetime, zone: tzinfo) -> dict[str, Any]:
        """Til skærmen, med alt det regnet ud, som den skal vise."""
        machines = []
        for key, machine in self.machines.items():
            usual = self.usual(key)
            best = self.best(key, prices, now, zone)
            mine = self.beside(key, prices, now)
            cost = mine.cost(now, usual["shape"])
            planned = ends = None
            if plan := machine["plan"]:
                start, then = (
                    datetime.fromisoformat(plan["start"]),
                    self.usual(key, plan.get("program", "")),
                )
                planned = mine.cost(start, then["shape"])
                ends = _iso(start + timedelta(hours=then["hours"]))
            run = machine["run"]
            machines.append(
                {
                    **{
                        k: v
                        for k, v in machine.items()
                        if k not in ("last", "run", "calm", "cycle", "told", "drive")
                    },
                    "id": key,
                    "usual": {k: v for k, v in usual.items() if k != "shape"},
                    "best": best
                    and {
                        "start": _iso(best["start"]),
                        "end": _iso(best["end"]),
                        "cost": round(best["cost"], 4),
                        "sun": round(mine.free(best["start"], usual["shape"]), 2),
                        "co2": mine.grams(best["start"], usual["shape"]),
                    },
                    "level": self.levels.get(key),
                    "charge": self.charge_view(key),
                    "now": None if cost is None else round(cost, 4),
                    "co2": mine.grams(now, usual["shape"]),
                    "ends": ends,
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
                gas = [g for i in range(4) if (g := prices.co2.get(hour + QUARTER * i)) is not None]
                hours.append(
                    {
                        "start": _iso(hour),
                        "price": round(price_then, 4),
                        "level": prices.level(hour, zone, price_then) or "normal",
                        "co2": round(sum(gas) / len(gas)) if gas else None,
                        "sun": round(
                            sum(prices.sun.get(hour + QUARTER * i, 0) for i in range(4)), 2
                        ),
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
            "paused": self.paused,
            "solar": bool(prices.sun),
            "price": None if price is None else round(price, 4),
            "level": prices.level(now, zone),
            "co2": prices.co2.get(floor(now)),
            "leaks": self.leaks,
            "hours": hours,
            "now": _iso(now),
        }

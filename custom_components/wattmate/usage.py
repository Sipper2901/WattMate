"""Brugt strøm i kWh og penge, for hele huset og for hver enhed med en måler.

Tallene kommer fra Home Assistants egen statistik, som gemmer hver måler time for time. Derfor er
de der også for en enhed, der først bliver vist senere, og for tiden før WattMate."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Iterable, Mapping
from datetime import UTC, date, datetime, timedelta
from itertools import pairwise
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_system import METRIC_SYSTEM

from .book import EACH, PERIODS
from .const import DOMAIN, FLOWS
from .warmth import against_weather, outdoor, thermometers

HOUR = 3600
GUESS_FROM = 3 * 24 * HOUR  # så længe skal der være målt, før resten af måneden bliver gættet
ENERGY, POWER = ("Wh", "kWh", "MWh"), ("W", "kW", "MW")
UNITS = {"energy": "kWh", "power": "kW", "volume": "m³", "temperature": "°C"}
# Vand og varme: enheden -> (den, der bliver vist, og hvor mange af dem det er)
SHOWN: dict[str, tuple[str, float]] = {
    "m³": ("m³", 1), "L": ("m³", 0.001), "mL": ("m³", 1e-6), "gal": ("m³", 0.003785411784),
    "ft³": ("m³", 0.028316846592), "CCF": ("m³", 2.8316846592), "MCF": ("m³", 28.316846592),
    "Wh": ("kWh", 0.001), "kWh": ("kWh", 1), "MWh": ("kWh", 1000),
    "kJ": ("kWh", 1 / 3600), "MJ": ("kWh", 1 / 3.6), "GJ": ("kWh", 1000 / 3.6),
    "kcal": ("kWh", 0.001163), "Mcal": ("kWh", 1.163), "Gcal": ("kWh", 1163),
}  # fmt: skip
WATER = re.compile(r"vand(?!varm)|water|drik")
HEAT = re.compile(r"varme|heat|fjern|district|gas|kamstrup|multical")
QUIET = 6  # timer i træk
EVENING, MORNING = 23, 6  # natten er fra kl. 23 til kl. 6
PAIRED = 28  # så mange dage skal være målt begge år, før de bliver sammenlignet
NIGHT = range(5)  # timerne fra midnat, hvor der burde være stille
DRIP = 0.001  # m³ i timen. Mindre kan være en dryppende hane eller en unøjagtig måler
BIG_DAY = {"water": 0.15, "heat": 8.0}  # så mange m³ eller kWh mere end normalt siges der til om
ROLLING = {"day": 1, "week": 7, "month": 30}  # dage
CALENDAR = {"quarter": 3, "half": 6, "year": 12}  # måneder
# Tællere, der begynder forfra, er et dårligere gæt end enhedens samlede forbrug
MORE = (30, 1.3)  # så mange watt og så meget mere hele døgnet er værd at sige til om
SHORT = re.compile(
    r"today|yesterday|daily|week|month|year|hour|i_dag|i_gaar|i_gar|dogn|maaned|maned|seneste|last"
)

type Hours = dict[float, float]  # {timens start: kWh}


def starts(now: datetime) -> dict[str, float]:
    """Hvornår hver periode begynder. now er lokal tid."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    out = {"today": midnight.timestamp()}
    for key, days in ROLLING.items():
        out[key] = now.timestamp() - days * 24 * HOUR
    for key, months in CALENDAR.items():
        year, month = divmod(now.year * 12 + now.month - 1 - months, 12)
        last = (date(year + (month + 1) // 12, (month + 1) % 12 + 1, 1) - timedelta(days=1)).day
        out[key] = now.replace(year=year, month=month + 1, day=min(now.day, last)).timestamp()
    return out


def total(
    hours: Hours, prices: Mapping[float, float], start: float, end: float = float("inf")
) -> dict[str, Any]:
    """kWh og penge fra start til end. missing = kWh, hvor prisen ikke kendes."""
    kwh = cost = missing = 0.0
    for hour, used in hours.items():
        part = min(1.0, (hour + HOUR - start) / HOUR)  # den første time er kun delvis med
        if part <= 0 or hour >= end:
            continue
        kwh += used * part
        price = prices.get(hour)
        if price is None:
            missing += used * part
        else:
            cost += used * part * price
    known = kwh == 0 or missing < kwh
    return {
        "kwh": round(kwh, 3),
        "cost": round(cost, 2) if known else None,
        "missing": round(missing, 3),
    }


def summary(hours: Hours, prices: Mapping[float, float], now: datetime) -> dict[str, Any]:
    """Alle perioder for én måler, og hvornår dens data begynder."""
    first = min(hours, default=None)
    begin = starts(now)
    return {
        "from": first and datetime.fromtimestamp(first, UTC).isoformat(),
        "periods": {
            key: {
                **total(hours, prices, begin[key]),
                # Er der data for hele perioden? En time fra eller til er lige meget
                "full": first is not None and first <= begin[key] + HOUR,
            }
            for key in PERIODS
        },
    }


def unusual(hours: Hours, now: datetime, least: float) -> tuple[float, float] | None:
    """(i går, en almindelig dag), hvis der i går blev brugt langt mere end ellers.

    Det skal være mere end 75 % over det almindelige, mere end alle dage de sidste fire uger og
    mindst least mere, så en travl søndag i et lille hjem ikke giver besked."""
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    # Døgn efter uret derhjemme, også når det bliver stillet
    edges = [(midnight - timedelta(days=i)).timestamp() for i in range(30)]
    days = []
    for end, start in pairwise(edges):
        rows = [k for h, k in hours.items() if start <= h < end]
        days.append(sum(rows) if len(rows) >= 22 else None)
    last, before = days[0], sorted(d for d in days[1:] if d is not None)
    if last is None or len(before) < 14:
        return None
    usual = before[len(before) // 2]
    if last <= usual * 1.75 or last <= before[-1] * 1.1 or last - usual < least:
        return None
    return last, usual


def always(hours: Hours, now: datetime, ago: int = 0) -> float | None:
    """Det, der altid bliver brugt, i watt: de seks timer i træk den sidste uge med det laveste
    forbrug. Et køleskab går til og fra, så én time er ikke nok. None = der er målt for kort tid.

    ago er, hvor mange dage der skal ses tilbage."""
    last = now.timestamp() // HOUR * HOUR - HOUR - ago * 24 * HOUR
    begin = last - 7 * 24 * HOUR
    rows = {h: k for h, k in hours.items() if begin <= h < last}
    if len(rows) < 5 * 24:
        return None
    found = []
    for hour in rows:
        part = [rows.get(hour + HOUR * i) for i in range(QUIET)]
        if None not in part:
            found.append(sum(p or 0.0 for p in part) / QUIET)
    return round(min(found) * 1000, 1) if found else None


def hidden(
    house: Hours, meters: Iterable[tuple[str, Hours]], prices: Mapping[float, float], now: datetime
) -> dict[str, Any] | None:
    """Strøm, der bliver brugt hele døgnet, og hvad den koster om året."""
    recent = [p for h, p in prices.items() if h >= now.timestamp() - 30 * 24 * HOUR]
    price = sum(recent) / len(recent) if recent else None

    def row(name: str, watts: float, before: float | None = None) -> dict[str, Any]:
        kwh = watts * 8.76
        cost = None if price is None else round(kwh * price, 2)
        more = None if before is None else round(watts - before, 1)  # siden for fire uger siden
        return {
            "name": name, "watts": round(watts, 1), "kwh": round(kwh), "cost": cost, "more": more,
        }  # fmt: skip

    whole = always(house, now)
    rows = [
        row(name, w, always(h, now, 28))
        for name, h in meters
        if (w := always(h, now)) is not None and w >= 0.5
    ]
    if whole is None and not rows:
        return None
    rows.sort(key=lambda r: -r["watts"])
    known = sum(r["watts"] for r in rows)
    return {
        "house": None if whole is None else row("", whole, always(house, now, 28)),
        # Det, ingen af målerne kan forklare
        "rest": row("", whole - known) if whole is not None and rows and whole > known else None,
        "rows": rows,
    }


def grown(hours: Hours, now: datetime) -> tuple[float, float] | None:
    """(watt nu, watt for fire uger siden), hvis der bliver brugt klart mere hele døgnet."""
    new, old = always(hours, now), always(hours, now, 28)
    if new is None or old is None or new < old + MORE[0] or new < old * MORE[1]:
        return None
    return new, old


def usual_day(hours: Hours, now: datetime) -> dict[int, float]:
    """Husets forbrug i hver af døgnets timer, som det var i gennemsnit de sidste to uger."""
    last = now.timestamp() // HOUR * HOUR - HOUR
    rows: dict[int, list[float]] = {}
    for hour, kwh in hours.items():
        if last - 14 * 24 * HOUR <= hour < last:
            local = datetime.fromtimestamp(hour, now.tzinfo)
            rows.setdefault(local.hour, []).append(kwh)
    return {h: sum(r) / len(r) for h, r in rows.items()}


def bill(
    hours: Hours, prices: Mapping[float, float], fees: float, now: datetime
) -> dict[str, Any] | None:
    """Regningen for denne måned: indtil nu, et skøn for hele måneden, og sidste måned.

    Skønnet bruger de seneste 28 dages forbrug pr. time og gennemsnitlige pris."""
    if not hours:
        return None
    first = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    before = (first - timedelta(days=1)).replace(day=1)
    after = (first + timedelta(days=32)).replace(day=1)
    data, at = min(hours), now.timestamp()
    out: dict[str, Any] = {
        "month": f"{first:%Y-%m}",
        "fees": round(fees, 2),
        "now": total(hours, prices, first.timestamp()),
        "about": None,
        "last": None,
    }
    if data <= before.timestamp() + HOUR:
        last = total(hours, prices, before.timestamp(), first.timestamp())
        if last["cost"] is not None:
            out["last"] = {**last, "sum": round(last["cost"] + fees, 2)}
    begin = max(data, at - 28 * 24 * HOUR)
    recent = total(hours, prices, begin)
    priced = recent["kwh"] - recent["missing"]  # kan blive rundet ned til ingenting
    if at - begin < GUESS_FROM or recent["cost"] is None or priced <= 0:
        return out
    price = recent["cost"] / priced
    # Resten af måneden, og dens begyndelse, hvis der ikke er målt fra den 1.
    unknown = after.timestamp() - at + max(0.0, data - first.timestamp())
    more = recent["kwh"] / (at - begin) * unknown
    cost = (out["now"]["cost"] or 0) + (out["now"]["missing"] + more) * price
    out["about"] = {
        "kwh": round(out["now"]["kwh"] + more, 3),
        "cost": round(cost, 2),
        "sum": round(cost + fees, 2),
    }
    return out


def months(
    hours: Hours, prices: Mapping[float, float], fees: float, now: datetime
) -> list[dict[str, Any]]:
    """De hele måneder, der er tal for, det seneste år. Den ældste står først.

    Kendes prisen ikke for mere end lidt af måneden, er der ingen penge på den."""
    end, out = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0), []
    for _ in range(12):
        begin = (end - timedelta(days=1)).replace(day=1)
        if min(hours, default=now.timestamp()) > begin.timestamp() + HOUR:
            break
        row = total(hours, prices, begin.timestamp(), end.timestamp())
        known = row["cost"] is not None and row["missing"] <= row["kwh"] * 0.05
        cost = round(row["cost"] + fees, 2) if known else None
        out.append({"month": f"{begin:%Y-%m}", "kwh": row["kwh"], "cost": cost})
        end = begin
    return out[::-1]


def night(
    house: Hours, meters: Iterable[tuple[str, Hours]], prices: Mapping[float, float], now: datetime
) -> dict[str, Any] | None:
    """Hvad den seneste hele nat blev brugt på. None = der er ikke målt."""
    end = now.replace(hour=MORNING, minute=0, second=0, microsecond=0)
    if now < end + timedelta(hours=1):  # den sidste time er ikke gjort op endnu
        end -= timedelta(days=1)
    begin = (end - timedelta(days=1)).replace(hour=EVENING)
    span = begin.timestamp(), end.timestamp()

    def row(name: str, hours: Hours) -> dict[str, Any]:
        used = total(hours, prices, *span)
        return {"name": name, "kwh": used["kwh"], "cost": used["cost"]}

    whole = row("", house) if any(span[0] <= h < span[1] for h in house) else None
    rows = [r for name, hours in meters if (r := row(name, hours))["kwh"] >= 0.01]
    if whole is None and not rows:
        return None
    rows.sort(key=lambda r: -r["kwh"])
    left, known = None, sum(r["kwh"] for r in rows)
    if whole and rows and whole["kwh"] - known >= 0.01:
        kwh = round(whole["kwh"] - known, 3)
        cost = None if whole["cost"] is None else round(whole["cost"] * kwh / whole["kwh"], 2)
        left = {"name": "", "kwh": kwh, "cost": cost}
    return {"day": f"{end:%Y-%m-%d}", "house": whole, "rest": left, "rows": rows}


def _year_before(day: date) -> date:
    leap = (day.month, day.day) == (2, 29)
    return day.replace(year=day.year - 1, day=28 if leap else day.day)


def against_last_year(
    days: Mapping[date, float], prices: Mapping[float, float], now: datetime
) -> dict[str, Any] | None:
    """Det seneste år mod året før. Kun de dage, der er målt begge år, bliver talt med."""
    first = min(days, default=now.date())  # den dag, målingen begyndte, er ikke hel
    rows: dict[str, dict[str, Any]] = {}
    paired = 0
    for back in range(365, 0, -1):
        day = now.date() - timedelta(days=back)
        old = _year_before(day)
        if old <= first or day not in days or old not in days:
            continue
        paired += 1
        month = f"{day:%Y-%m}"
        row = rows.setdefault(month, {"month": month, "now": 0.0, "before": 0.0})
        row["now"] += days[day]
        row["before"] += days[old]
    if paired < PAIRED:
        return None
    used, before = (sum(r[k] for r in rows.values()) for k in ("now", "before"))
    recent = [p for h, p in prices.items() if h >= now.timestamp() - 30 * 24 * HOUR]
    cost = round((used - before) * sum(recent) / len(recent), 2) if recent else None
    months = [
        {**r, "now": round(r["now"], 1), "before": round(r["before"], 1)} for r in rows.values()
    ]
    return {
        "days": paired, "now": round(used, 1), "before": round(before, 1), "cost": cost,
        "months": months,
    }  # fmt: skip


@callback
def candidates(hass: HomeAssistant, used: Iterable[str]) -> list[dict[str, Any]]:
    """Målere, der kan tilføjes. best er det bedste valg for en enhed, der ikke er med endnu."""
    used, entities, devices = set(used), er.async_get(hass), dr.async_get(hass)

    def device_of(entity: str) -> str | None:
        return row.device_id if (row := entities.async_get(entity)) else None

    taken = {d for e in used if (d := device_of(e))}
    rows, best = [], {}
    for state in hass.states.async_all("sensor"):
        unit, kind = (state.attributes.get(k) for k in ("unit_of_measurement", "state_class"))
        energy = unit in ENERGY and kind in ("total", "total_increasing")
        if state.entity_id in used or not (energy or (unit in POWER and kind == "measurement")):
            continue
        key = device_of(state.entity_id)
        device = devices.async_get(key) if key else None
        name = (device.name_by_user or device.name) if device else None
        row = {"id": state.entity_id, "name": str(state.name), "device": name or "", "best": False}
        rows.append(row)
        if key and key not in taken:
            try:
                size = float(state.state)
            except ValueError:
                size = -1.0
            score = (energy, not SHORT.search(state.entity_id), size)
            if key not in best or score > best[key][0]:
                best[key] = (score, row)
    for _, row in best.values():
        row["best"] = True
    return sorted(rows, key=lambda r: (not r["best"], (r["device"] or r["name"]).casefold()))


@callback
def flow_candidates(hass: HomeAssistant, used: Iterable[str]) -> list[dict[str, str]]:
    """Målere af vand og varme, der kan tilføjes."""
    used, rows = set(used), []
    for state in hass.states.async_all("sensor"):
        unit, kind = (state.attributes.get(k) for k in ("unit_of_measurement", "device_class"))
        if (
            state.entity_id in used
            or unit not in SHOWN
            or state.attributes.get("state_class") not in ("total", "total_increasing")
        ):
            continue
        words = f"{state.entity_id} {state.name}".casefold()
        volume = SHOWN[unit][0] == "m³"
        wet = volume and kind != "gas" and (WATER.search(words) or not HEAT.search(words))
        if kind == "water" or wet:
            what = "water"
        elif volume or unit not in ENERGY or HEAT.search(words):
            what = "heat"
        else:
            continue  # en almindelig elmåler
        rows.append({"id": state.entity_id, "name": str(state.name), "kind": what})
    return sorted(rows, key=lambda r: (r["kind"] != "water", r["name"].casefold()))


async def energy_flows(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Vand og varme fra Home Assistants energi-overblik, og prisen, hvis den er skrevet dér."""
    if "energy" not in hass.config.components:
        return []
    from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

    data: Any = (await async_get_manager(hass)).data or {}
    rows = [
        {
            "id": row["stat_energy_from"],
            "name": str(row.get("name") or ""),
            "kind": "water" if row["type"] == "water" else "heat",
            "price": row.get("number_energy_price"),
        }
        for row in data.get("energy_sources", [])
        if row.get("type") in ("gas", "water") and row.get("stat_energy_from")
    ]
    rows += [
        {
            "id": row["stat_consumption"],
            "name": str(row.get("name") or ""),
            "kind": "water",
            "price": None,
        }
        for row in data.get("device_consumption_water", [])
        if row.get("stat_consumption")
    ]
    # Står en måler begge steder, er det den første, der har prisen
    first: dict[str, dict[str, Any]] = {}
    for row in rows:
        first.setdefault(row["id"], row)
    rows = list(first.values())
    gallons = hass.config.units is not METRIC_SYSTEM
    for row in rows:
        # Home Assistant regner prisen på vand pr. m³, uanset hvad måleren tæller i. Prisen på gas
        # er derimod pr. den enhed, måleren har
        water = "gal" if gallons else "m³"
        unit = SHOWN.get(water if row["kind"] == "water" else _unit(hass, row["id"]))
        good = isinstance(row["price"], int | float) and unit
        row["price"] = round(row["price"] / unit[1], 4) if good and unit else None
    return rows


def _unit(hass: HomeAssistant, entity: str) -> str:
    state = hass.states.get(entity)
    return str(state.attributes.get("unit_of_measurement")) if state else ""


def merge_flows(chosen: list[dict[str, Any]], found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Dem fra energi-overblikket kommer med af sig selv. Ens egen pris går forud."""
    prices = {f["id"]: f["price"] for f in found}
    usual = {"fee": None, "watch": True, "drain": None, "source": None, "budget": 0.0}
    rows = [{**usual, **f, "known": prices.get(f["id"])} for f in chosen]
    known = {f["id"] for f in chosen}
    for row in found:
        if row["id"] not in known:
            night = row["kind"] == "water"
            more = {"known": row["price"], "price": None, "show": True, "night": night}
            rows.append({**usual, **row, **more})
    return rows


async def flows(
    usage: Usage, settings: Mapping[str, Any], now: datetime, outside: str = ""
) -> list[dict[str, Any]]:
    """Brugt vand og varme i de samme perioder som strømmen, og varmen mod vejret."""
    rows = merge_flows(settings["flows"], await energy_flows(usage.hass))
    hours, out = await usage.hours([*(r["id"] for r in rows), outside], now), []
    temps = hours.get(outside, {})
    for row in rows:
        mine, state = hours.get(row["id"], {}), usage.hass.states.get(row["id"])
        price = row["known"] if row["price"] is None else row["price"]
        if price is not None:
            price += row["drain"] or 0
        prices = {} if price is None else dict.fromkeys(mine, price)
        name = row["name"] or (str(state.name) if state else row["id"])
        usual = "m³" if row["kind"] == "water" else "kWh"
        shown = SHOWN.get(_unit(usage.hass, row["id"]), (usual, 1))[0]
        # Den faste afgift er pr. år, ligesom på regningen
        month = None if price is None else bill(mine, prices, (row["fee"] or 0) / 12, now)
        weather = against_weather(mine, temps, now) if row["kind"] == "heat" and temps else None
        row |= {"weather": weather}
        row |= {"name": name, "unit": shown, "bill": month, **summary(mine, prices, now)}
        # Prisen dengang er ikke gemt, så alle månederne er med prisen, som den er nu
        out.append({**row, "months": months(mine, prices, (row["fee"] or 0) / 12, now)})
    return sorted(out, key=lambda r: (FLOWS.index(r["kind"]), r["name"].casefold()))


async def running_water(
    usage: Usage, settings: Mapping[str, Any], now: datetime
) -> dict[str, tuple[str, float | None]]:
    """{måler: (navn, liter)} for i nat. 0 liter = der var stille, og None = det vides ikke."""
    rows = merge_flows(settings["flows"], await energy_flows(usage.hass))
    rows = [r for r in rows if r["night"]]
    hours = await usage.hours((r["id"] for r in rows), now)
    midnight = starts(now)["today"]
    out: dict[str, tuple[str, float | None]] = {}
    for row in rows:
        night = [hours.get(row["id"], {}).get(midnight + HOUR * i) for i in NIGHT]
        used = [n or 0.0 for n in night]
        state = usage.hass.states.get(row["id"])
        name = row["name"] or (str(state.name) if state else row["id"])
        litres = sum(used) * 1000 if min(used) >= DRIP - 1e-9 else 0.0
        out[row["id"]] = (name, None if None in night else litres)
    return out


async def big_days(
    usage: Usage, settings: Mapping[str, Any], now: datetime
) -> list[tuple[str, str, str, float, float]]:
    """(måler, navn, slags, i går, normalt) for det, der brugte usædvanligt meget i går."""
    rows = merge_flows(settings["flows"], await energy_flows(usage.hass))
    rows = [r for r in rows if r["watch"]]
    hours, out = await usage.hours((r["id"] for r in rows), now), []
    for row in rows:
        if found := unusual(hours.get(row["id"], {}), now, BIG_DAY[row["kind"]]):
            state = usage.hass.states.get(row["id"])
            name = row["name"] or (str(state.name) if state else row["id"])
            out.append((row["id"], name, row["kind"], *found))
    return out


async def growing(
    usage: Usage, settings: Mapping[str, Any], house: str, now: datetime
) -> dict[str, tuple[str, float, float]]:
    """{måler: (navn, watt nu, watt før)} for det, der er begyndt at bruge mere hele døgnet.

    Nøglen er tom for hele huset."""
    grid, _, devices = await energy_overview(usage.hass)
    grid = grid or [house] * bool(house)
    meters = [m for m in merge(settings["meters"], devices) if m["show"]]
    hours = await usage.hours([*grid, *(m["id"] for m in meters)], now)
    out: dict[str, tuple[str, float, float]] = {}
    if found := grown(add(hours.get(g, {}) for g in grid), now):
        out[""] = ("", *found)
    for meter in meters:
        if found := grown(hours.get(meter["id"], {}), now):
            state = usage.hass.states.get(meter["id"])
            name = meter["name"] or (str(state.name) if state else meter["id"])
            out[meter["id"]] = (name, *found)
    return out


async def energy_overview(hass: HomeAssistant) -> tuple[list[str], list[str], list[dict[str, str]]]:
    """Fra Home Assistants energi-overblik: husets målere, deres udgift og enhederne."""
    if "energy" not in hass.config.components:
        return [], [], []
    from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

    data: Any = (await async_get_manager(hass)).data or {}
    known = (hass.data.get("energy") or {}).get("cost_sensors") or {}
    grid, costs = [], []
    for source in data.get("energy_sources", []):
        if source.get("type") != "grid":
            continue
        for row in (source, *(source.get("flow_from") or [])):
            if meter := row.get("stat_energy_from"):
                grid.append(meter)
                if cost := row.get("stat_cost") or known.get(meter):
                    costs.append(cost)
    # Mangler udgiften for en af målerne, kan prisen ikke regnes ud
    costs = costs if len(costs) == len(grid) else []
    devices = [
        {"id": row["stat_consumption"], "name": str(row.get("name") or "")}
        for row in data.get("device_consumption", [])
        if row.get("stat_consumption")
    ]
    return grid, costs, devices


class Usage:
    """Læser statistikken. Hele timer ændrer sig ikke, så de huskes til næste gang."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self._hours: dict[str, Hours] = {}
        self._day: date | None = None
        self._days: tuple[Any, dict[date, float]] = (None, {})
        self._lock = asyncio.Lock()

    async def _ask(self, ids: set[str], start: float, period: str) -> dict[str, list[Any]]:
        from homeassistant.components.recorder import get_instance  # noqa: PLC0415
        from homeassistant.components.recorder.statistics import (  # noqa: PLC0415
            statistics_during_period,
        )

        return await get_instance(self.hass).async_add_executor_job(
            statistics_during_period,
            self.hass,
            datetime.fromtimestamp(start, UTC),
            None,
            ids,
            period,
            UNITS,
            {"change", "mean"},
        )

    async def hours(self, ids: Iterable[str], now: datetime) -> dict[str, Hours]:
        """{måler: {time: kWh}} for 13-14 måneder. En pris-sensor giver timens gennemsnit."""
        ids = {i for i in ids if i}
        if not ids or "recorder" not in self.hass.config.components:
            return {}
        this_hour = now.timestamp() // HOUR * HOUR
        async with self._lock:
            if self._day != now.date():  # én gang om dagen læses alt, så rettelser kommer med
                self._day, self._hours = now.date(), {}
            # Fra den 1. og en måned før, så den samme måned og de samme uger sidste år er hele
            year = datetime.fromtimestamp(starts(now)["year"], now.tzinfo) - timedelta(days=31)
            year = year.replace(day=1, hour=0)
            begin = year.timestamp() // HOUR * HOUR
            new = ids - self._hours.keys()
            for group, start in ((new, begin), (ids - new, this_hour - 3 * HOUR)):
                if not group:
                    continue
                found = await self._ask(group, start, "hour")
                for key in group:
                    self._hours.setdefault(key, {}).update(
                        {r["start"]: v for r in found.get(key, []) if (v := _value(r)) is not None}
                    )
            out = {key: dict(self._hours[key]) for key in ids}
        # Timen, der er i gang, og den før, hvis den ikke er gjort op endnu
        recent = await self._ask(ids, this_hour - HOUR, "5minute")
        for key in ids:
            fresh: dict[float, list[float]] = {}
            for row in recent.get(key, []):
                if (value := _value(row)) is not None:
                    part = value if row.get("change") is not None else value / 12
                    fresh.setdefault(row["start"] // HOUR * HOUR, []).append(part)
            for hour, parts in fresh.items():
                out[key].setdefault(hour, sum(parts))
        return out

    async def days(self, ids: Iterable[str], now: datetime) -> dict[date, float]:
        """kWh for hver hel dag i to år, alle målerne lagt sammen. Læses én gang om dagen."""
        chosen = {i for i in ids if i}
        if not chosen or "recorder" not in self.hass.config.components:
            return {}
        key = (now.date(), frozenset(chosen))
        async with self._lock:
            if self._days[0] != key:
                begin = now.replace(hour=0, minute=0, second=0, microsecond=0)
                found = await self._ask(chosen, (begin - timedelta(days=732)).timestamp(), "day")
                out: dict[date, float] = {}
                for row in (r for rows in found.values() for r in rows):
                    if (value := _value(row)) is not None:
                        day = datetime.fromtimestamp(row["start"], now.tzinfo).date()
                        kwh = value if row.get("change") is not None else value * 24
                        out[day] = out.get(day, 0.0) + kwh
                self._days = key, out
            return dict(self._days[1])


def _value(row: Mapping[str, Any]) -> float | None:
    """kWh i perioden. En måler af watt har et gennemsnit i stedet for en ændring."""
    if (change := row.get("change")) is not None:
        return max(0.0, change)  # en tæller, der er skiftet ud, har ikke brugt minus
    return row.get("mean")


def add(rows: Iterable[Hours]) -> Hours:
    """Flere målere lagt sammen."""
    out: Hours = {}
    for hours in rows:
        for hour, kwh in hours.items():
            out[hour] = out.get(hour, 0) + kwh
    return out


@callback
def price_sensor(hass: HomeAssistant) -> str:
    """Vores egen sensor med prisen nu. Dens statistik er prisen, som den var i hver time."""
    return er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "price") or ""


def past_prices(
    own: Hours, slots: Mapping[datetime, float], spent: Hours, used: Hours
) -> dict[float, float]:
    """Prisen i hver time: den, WattMate viste, og før det energi-overblikkets udgift pr. kWh."""
    out = {h: cost / used[h] for h, cost in spent.items() if used.get(h, 0) > 0.01}
    known: dict[float, list[float]] = {}
    for when, price in slots.items():
        known.setdefault(when.timestamp() // HOUR * HOUR, []).append(price)
    out.update({h: sum(p) / len(p) for h, p in known.items()})
    out.update(own)
    return out


def merge(chosen: list[dict[str, Any]], found: list[dict[str, str]]) -> list[dict[str, Any]]:
    """Enhederne fra energi-overblikket kommer med af sig selv, til de bliver slået fra."""
    known = {m["id"] for m in chosen}
    return [*chosen, *({**f, "show": True} for f in found if f["id"] not in known)]


async def overview(
    usage: Usage,
    settings: Mapping[str, Any],
    house: str,
    slots: Mapping[datetime, float],
    fees: float,
    now: datetime,
) -> dict[str, Any]:
    """Alt til siden med forbrug. Også det, der er slået fra, så det er klar med det samme."""
    hass = usage.hass
    grid, costs, devices = await energy_overview(hass)
    grid = grid or [house] * bool(house)
    meters = merge(settings["meters"], devices)
    own = price_sensor(hass)
    found = await usage.hours([*grid, *costs, own, *(m["id"] for m in meters)], now)
    whole = add(found.get(g, {}) for g in grid)
    spent = add(found.get(c, {}) for c in costs)
    prices = past_prices(_sensor_only(found.get(own, {}), now), slots, spent, whole)
    thermo = thermometers(hass)
    outside = outdoor(settings["outdoor"], thermo)
    rows, flowing = [], await flows(usage, settings, now, outside)
    for meter in meters:
        state = hass.states.get(meter["id"])
        name = meter["name"] or (str(state.name) if state else meter["id"])
        rows.append({**meter, "name": name, **summary(found.get(meter["id"], {}), prices, now)})
    each = [(r["name"], found.get(r["id"], {})) for r in rows if r["show"]]
    return {
        "house": summary(whole, prices, now) if grid else None,
        "bill": bill(whole, prices, fees, now),
        "months": months(whole, prices, fees, now),
        "years": against_last_year(await usage.days(grid, now), prices, now),
        "hidden": hidden(whole, each, prices, now),
        "night": night(whole, each, prices, now),
        "meters": sorted(rows, key=lambda r: -r["periods"]["month"]["kwh"]),
        "other": candidates(hass, [*grid, *(m["id"] for m in meters)]),
        "flows": flowing,
        "outdoor": outside,
        "thermometers": thermo,
        "other_flows": flow_candidates(hass, (f["id"] for f in flowing)),
        "periods": {"house": settings["periods_house"], "each": settings["periods_each"]},
        "all": {"house": list(PERIODS), "each": list(EACH)},
        "now": now.astimezone(dt_util.UTC).isoformat(),
    }


async def house_hours(
    usage: Usage, house: str, slots: Mapping[datetime, float], now: datetime
) -> tuple[Hours, dict[float, float]]:
    """Husets forbrug og prisen i hver time, så langt tilbage de kendes."""
    grid, costs, _ = await energy_overview(usage.hass)
    grid, own = grid or [house] * bool(house), price_sensor(usage.hass)
    found = await usage.hours([*grid, *costs, own], now)
    whole, spent = (add(found.get(x, {}) for x in ids) for ids in (grid, costs))
    return whole, past_prices(_sensor_only(found.get(own, {}), now), slots, spent, whole)


async def house_day(usage: Usage, house: str, now: datetime) -> dict[int, float]:
    """Husets forbrug time for time på en almindelig dag. Tom, når der ikke er en måler."""
    grid, _, _ = await energy_overview(usage.hass)
    grid = grid or [house] * bool(house)
    found = await usage.hours(grid, now)
    return usual_day(add(found.get(g, {}) for g in grid), now)


def _sensor_only(own: Hours, now: datetime) -> Hours:
    """Prisen for timer, der er slut. De nyeste er lagt sammen af stykker og passer ikke."""
    last = now.timestamp() // HOUR * HOUR - HOUR
    return {h: p for h, p in own.items() if h < last}

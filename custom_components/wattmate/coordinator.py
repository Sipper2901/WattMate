"""WattMate i Home Assistant: læser priser og målere, holder planerne og sender beskeder."""

from __future__ import annotations

import logging
import math
import random
from datetime import date, datetime, timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, Event, EventStateChangedData, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.dispatcher import async_dispatcher_connect, async_dispatcher_send
from homeassistant.helpers.event import async_track_state_change_event, async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from . import danish, mates
from .book import Book, BookError, flat
from .const import (
    DOMAIN,
    EVENT_DONE,
    EVENT_ODD,
    PANEL_URL,
    SIGNAL,
    STARTED,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .prices import QUARTER, Prices, read

_LOGGER = logging.getLogger(__name__)
NORDPOOL = "nordpool:"  # Home Assistants egen Nord Pool har ingen liste i sensoren
POWER = {"W": 1, "kW": 1000, "MW": 1_000_000}
ENERGY = {"Wh": 0.001, "kWh": 1, "MWh": 1000}
KEEP = timedelta(days=2)
SAY = {
    "start": ("Start {name} nu", "Start {name} now"),
    "auto": ("{name} er startet", "{name} has started"),
    "late": ("{name} blev ikke startet", "{name} was not started"),
    "late_why": (
        "Home Assistant var ikke i gang på det planlagte tidspunkt. Vælg et nyt.",
        "Home Assistant wasn't running at the planned time. Choose a new one.",
    ),
    "failed": (
        "Den kunne ikke startes fra Home Assistant. Start den selv.",
        "It couldn't be started from Home Assistant. Start it yourself.",
    ),
    "cost": ("Den koster ca. {cost} nu", "It costs about {cost} now"),
    "cheap": ("Nu er det billigst", "This is the cheapest time"),
    "started": ("Startet", "Started"),
    "done": ("{name} er færdig", "{name} is done"),
    "used": ("Den brugte {kwh} kWh", "It used {kwh} kWh"),
    "used_cost": ("Den brugte {kwh} kWh for {cost}", "It used {kwh} kWh for {cost}"),
    "morning": ("Billigst strøm i dag: kl. {start}-{end}", "Cheapest power today: {start}-{end}"),
    "morning_text": (
        "{low} pr. kWh. Dyrest er kl. {top} med {high}.",
        "{low} per kWh. The highest is at {top} with {high}.",
    ),
    "odd": ("{name} bruger mere strøm end normalt", "{name} is using more power than usual"),
    "odd_text": (
        "De seneste tre gange har den brugt ca. {more} % mere. Det kan være kalk, et stoppet "
        "filter eller en fejl.",
        "The last three runs used about {more}% more. It could be limescale, a clogged filter "
        "or a fault.",
    ),
    "odd_task": (
        "Se efter fejl: bruger for meget strøm",
        "Check for a fault: using too much power",
    ),
    "odd_fixmate": (" Der er lavet en opgave i FixMate.", " A task was created in FixMate."),
    "today_plan": ("{name} starter", "{name} starts"),
    "today_tell": ("Start {name}", "Start {name}"),
    "today_run": ("{name} kører", "{name} is running"),
    "today_cheap": ("Billigst strøm {start}-{end}", "Cheapest power {start}-{end}"),
    "today_price": ("{cost} pr. kWh", "{cost} per kWh"),
}

# De samme som på skærmen. Andre maskiner får et lyn
ICONS = {
    "washer": "🧺", "dryer": "🌀", "dishwasher": "🍽️", "car": "🚗", "printer3d": "🖨️",
    "oven": "🍕",
}  # fmt: skip

type WattMateEntry = ConfigEntry[WattMate]


class WattMate:
    def __init__(self, hass: HomeAssistant, entry: WattMateEntry, version: str = "") -> None:
        self.agent = f"WattMate/{version} (+https://github.com/Sipper2901/WattMate)"
        self.hass = hass
        self.entry = entry
        self.book = Book()
        self.prices = Prices()
        self.store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._raw: dict[datetime, float] = {}  # priser, som de kom, uden moms og tarif
        self._source: tuple[Any, ...] | None = None
        self._parts: dict[datetime, dict[str, float]] = {}  # hvad prisen består af
        self._again: datetime | None = None  # næste gang, der hentes fra Strømligning
        self._firms: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}
        self._fetched: dict[date, datetime] = {}  # dage hentet fra Nord Pool
        self.seen: Book | None = None  # en backup, der er set, men ikke valgt endnu
        self._watched: set[str] = set()
        self._stop_watch: CALLBACK_TYPE | None = None

    async def load(self) -> None:
        self.book = Book(await self.store.async_load())
        self.watch()
        self.read_prices()
        self.entry.async_on_unload(self._unwatch)
        self.entry.async_on_unload(async_track_time_change(self.hass, self._minute, second=0))
        self.entry.async_on_unload(
            self.hass.bus.async_listen("mobile_app_notification_action", self._pressed)
        )
        self.entry.async_on_unload(async_dispatcher_connect(self.hass, mates.APPS, self._mates))
        # Nettet må ikke forsinke Home Assistants start
        self.entry.async_create_background_task(self.hass, self.fetch(), "wattmate prices")

    @property
    def now(self) -> datetime:
        return dt_util.utcnow()

    @property
    def zone(self):
        return dt_util.get_default_time_zone()

    def public(self) -> dict[str, Any]:
        data = self.book.public(self.prices, self.now, self.zone)
        data["mates"] = mates.apps(self.hass, DOMAIN)
        if self.book.settings["price"] == danish.SOURCE:
            for row in data["hours"]:
                row["parts"] = self._hour_parts(datetime.fromisoformat(row["start"]))
        return data

    def _hour_parts(self, start: datetime) -> dict[str, float] | None:
        """Timens pris delt op. Eget tillæg hører til elselskabet."""
        rows = [p for i in range(4) if (p := self._parts.get(start + QUARTER * i))]
        if not rows:
            return None
        out = {k: sum(r[k] for r in rows) / len(rows) for k in danish.PARTS}
        out["supplier"] += (self.book.settings["deal"] or {}).get("extra", 0)
        return {k: round(v, 4) for k, v in out.items()}

    def say(self, key: str, **values: Any) -> str:
        danish = (self.hass.config.language or "en").startswith("da")
        return SAY[key][0 if danish else 1].format(**values)

    def number(self, value: float, digits: int = 2) -> str:
        text = f"{value:.{digits}f}"
        danish = (self.hass.config.language or "en").startswith("da")
        return text.replace(".", ",") if danish else text

    def money(self, value: float) -> str:
        currency = self.hass.config.currency
        return f"{self.number(value)} {'kr.' if currency == 'DKK' else currency}"

    async def use_import(self, replace: bool) -> None:
        """Hent den backup, der lige er set."""
        if self.seen is None:
            raise BookError("gone")
        if replace:
            self.book = self.seen
        else:
            self.book.add_missing(self.seen)
        self.seen = None
        await self.changed()

    async def changed(self) -> None:
        """Gem, og fortæl det til skærme og enheder."""
        self.watch()
        self.read_prices()
        await self.store.async_save(self.book.dump())
        self.tell()
        await self.fetch()

    @callback
    def tell(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL)
        mates.news(self.hass, DOMAIN)

    # --- de andre Mate-apps ----------------------------------------------------------------

    @callback
    def join(self) -> None:
        self.entry.async_on_unload(
            mates.join(
                self.hass,
                DOMAIN,
                "WattMate",
                f"/{PANEL_URL}",
                today=self.for_today,
                counts=self.counts,
                best=self.best,
            )
        )

    @callback
    def _mates(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL)

    def for_today(self) -> list[dict[str, Any]]:
        now, rows = self.now, []
        local = now.astimezone(self.zone)
        midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        for key, machine in self.book.machines.items():
            row = {
                "id": key,
                "icon": ICONS.get(machine["kind"], "⚡"),
                "url": f"/{PANEL_URL}",
                "entities": [e for e in (machine["meter"], machine["starter"]) if e],
                "name": machine["name"],
            }
            if machine["odd"]:
                more = machine["odd"]["more"]
                text = self.say("odd", name=machine["name"])
                rows.append({**row, "id": f"{key}:odd", "text": text, "level": "now",
                             "note": f"+{more} %"})  # fmt: skip
            if machine["run"]:
                text = self.say("today_run", name=machine["name"])
                rows.append({**row, "text": text, "level": "running"})
            elif plan := machine["plan"]:
                if datetime.fromisoformat(plan["start"]) < midnight + timedelta(hours=6):
                    say = "today_plan" if plan["auto"] else "today_tell"
                    text = self.say(say, name=machine["name"])
                    rows.append({**row, "text": text, "level": "today", "when": plan["start"]})
        best, day = self.cheapest(local), self.prices.day(now, self.zone)
        # Er dagen næsten flad, er der intet at vinde
        if best and max(day) - min(day) >= 0.1 * abs(sum(day) / len(day)):
            clock = [f"{best[k].astimezone(self.zone):%H:%M}" for k in ("start", "end")]
            rows.append(
                {
                    "id": "cheap",
                    "icon": "⚡",
                    "text": self.say("today_cheap", start=clock[0], end=clock[1]),
                    "note": self.say("today_price", cost=self.money(best["cost"])),
                    "level": "info",
                    "url": f"/{PANEL_URL}",
                }
            )
        return rows

    def cheapest(self, local: datetime) -> dict[str, Any] | None:
        """De billigste tre timer i træk i resten af dagen."""
        midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return self.prices.best(local, [1 / 12] * 12, self.zone, until=dt_util.as_utc(midnight))

    def counts(self) -> list[dict[str, Any]]:
        return [
            {"id": key, "name": m["name"], "unit": unit, "value": m["total"][unit]}
            for key, m in self.book.machines.items()
            for unit in ("runs", "hours")
        ]

    def best(self, data: dict[str, Any]) -> dict[str, Any] | None:
        """Billigste start til noget i en anden app. after og before er tidspunkter."""
        hours, kwh = float(data["hours"]), float(data.get("kwh") or 1)
        if not (0 < hours <= 96 and 0 < kwh <= 1000):
            return None
        after = max(self.now, data.get("after") or self.now)
        shape = flat(hours, kwh)
        found = self.prices.best(after, shape, self.zone, until=data.get("before"))
        if found is None:
            return None
        return {**found, "now": self.prices.cost(self.now, shape)}

    async def _odd(self, key: str) -> None:
        """Maskinen bruger pludselig mere: sig det, og lav en opgave, hvis FixMate er her."""
        if (odd := self.book.check(key, self.now)) is None:
            return
        machine = self.book.machines[key]
        name, text = machine["name"], self.say("odd_text", more=odd["more"])
        self.hass.bus.async_fire(EVENT_ODD, {"machine": key, "name": name, **odd})
        task = await mates.call(
            self.hass,
            "fixmate",
            "task",
            {
                "ref": f"{DOMAIN}:{key}:power",
                "name": self.say("odd_task"),
                "note": text,
                "thing": name,
                "entities": [e for e in (machine["meter"], machine["starter"]) if e],
            },
        )
        if task:
            text += self.say("odd_fixmate")
        await self._push(self.say("odd", name=name), text, f"wattmate-odd-{key}")

    # --- priser ----------------------------------------------------------------------------

    def _from(self, entity: str, unit: Any = None) -> dict[datetime, float]:
        state = self.hass.states.get(entity)
        if state is None:
            return {}
        return read(
            state.attributes, state.attributes.get("unit_of_measurement") or unit, self.zone
        )

    @callback
    def read_prices(self) -> None:
        """Læs de valgte sensorer. Gårsdagens priser huskes, så en nat kan regnes færdig."""
        settings = self.book.settings
        source = (settings["price"], settings["tomorrow"])
        key = (*source, repr(settings["deal"]))
        if key != self._source:
            self._source, self._raw, self._fetched = key, {}, {}
            self._parts, self._again = {}, None
        if source[0] == danish.SOURCE:
            self._use()
            return
        first = self.hass.states.get(source[0]) if source[0] else None
        unit = first.attributes.get("unit_of_measurement") if first else None
        for entity in source:
            if entity and not entity.startswith(NORDPOOL):
                self._raw.update(self._from(entity, unit))
        self._use()

    @callback
    def _use(self) -> None:
        old = self.now - KEEP
        self._raw = {k: v for k, v in self._raw.items() if k >= old}
        self._parts = {k: v for k, v in self._parts.items() if k >= old}
        full = self.book.full_price
        self.prices = Prices({k: full(v, k, self.zone) for k, v in self._raw.items()})

    async def fetch(self) -> None:
        """Hent dagens og morgendagens priser, når de ikke kommer fra en sensor."""
        source = self.book.settings["price"]
        if source == danish.SOURCE:
            await self._fetch_deal()
            return
        if not source.startswith(NORDPOOL):
            return
        _, entry_id, area = source.split(":", 2)
        today = self.now.astimezone(self.zone).date()
        new = False
        for day in (today, today + timedelta(days=1)):
            asked = self._fetched.get(day)
            # Prøv igen hvert kvarter, til dagens priser er kommet
            if asked and (asked == datetime.max or self.now - asked < timedelta(minutes=14)):
                continue
            self._fetched[day] = self.now
            try:
                answer = await self.hass.services.async_call(
                    "nordpool",
                    "get_prices_for_date",
                    {"config_entry": entry_id, "date": day.isoformat(), "areas": [area]},
                    blocking=True,
                    return_response=True,
                )
            except HomeAssistantError as err:
                _LOGGER.debug("Nord Pool svarede ikke for %s: %s", day, err)
                continue
            rows = read({"prices": (answer or {}).get(area)}, "kr/MWh", self.zone)
            if rows and self.book.settings["price"] == source:
                self._raw.update(rows)
                self._fetched[day] = datetime.max
                new = True
        if new:
            self._use()
            self.tell()

    # --- dansk elaftale --------------------------------------------------------------------

    async def _get(self, url: str, **params: Any) -> Any:
        """Hent JSON. Adressen kommer aldrig i loggen."""
        try:
            async with async_get_clientsession(self.hass).get(
                url,
                params=params,
                headers={"User-Agent": self.agent},
                timeout=aiohttp.ClientTimeout(total=40),
            ) as answer:
                if answer.status == 429:
                    raise BookError("busy")
                if answer.status != 200:
                    raise BookError("net")
                return await answer.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            if isinstance(err, BookError):
                raise
            raise BookError("net") from err

    async def _deal_prices(self, deal: dict[str, Any]) -> Any:
        """Priserne fra midnat og så langt frem, som de kendes."""
        midnight = self.now.astimezone(self.zone).replace(hour=0, minute=0, second=0, microsecond=0)
        start = f"{dt_util.as_utc(midnight):%Y-%m-%dT%H:%M:%S}.000Z"
        ask = {"supplierId": deal["supplier"], "from": start, "forecast": "false"}
        if deal["product"]:
            ask["productId"] = deal["product"]
            if deal["own"] is not None:
                ask["electricityPrice"] = str(round(deal["own"] / danish.VAT, 6))
        slots, parts = danish.prices(await self._get(f"{danish.API}/prices", **ask))
        if not slots:
            raise BookError("net")
        return slots, parts

    async def _fetch_deal(self) -> None:
        deal = self.book.settings["deal"]
        if not deal or (self._again and self.now < self._again):
            return
        spread = random.random()
        self._again = self.now + timedelta(minutes=15 + 10 * spread)
        try:
            slots, parts = await self._deal_prices(deal)
        except BookError as err:
            if str(err) == "busy":
                self._again = self.now + timedelta(hours=1 + spread)
            _LOGGER.debug("Priserne kunne ikke hentes: %s", err)
            return
        if deal == self.book.settings["deal"]:  # aftalen kan være skiftet imens
            self._got(slots, parts, spread)
            self.tell()

    def _got(self, slots: Any, parts: Any, spread: float) -> None:
        self._raw.update(slots)
        self._parts.update(parts)
        end = max(slots) + QUARTER
        self._again = danish.next_try(self.now.astimezone(self.zone), end, spread)
        self._use()

    async def grids(self, address: str | None) -> dict[str, Any]:
        """Netselskaberne, og det, der passer til hjemmet eller til den valgte adresse."""
        place: tuple[float, float] | None = self.hass.config.latitude, self.hass.config.longitude
        if address:
            if not danish.UUID.match(address):
                raise BookError("invalid")
            place = danish.point(await self._get(f"{danish.ADDRESS}/{address}", token=danish.TOKEN))
        rows = danish.suppliers(await self._get(f"{danish.API}/suppliers"))
        if not rows:
            raise BookError("net")
        found = ""
        if place and danish.inside(*place):
            try:
                # Rundet til ca. 100 meter. Det er nok til at finde netselskabet
                lat, lon = (round(x, 3) for x in place)
                hits = danish.suppliers(
                    await self._get(f"{danish.API}/suppliers/find", lat=lat, long=lon)
                )
            except BookError:
                hits = []
            found = hits[0]["id"] if hits else ""
        return {"grids": rows, "found": found}

    async def search_address(self, text: str) -> dict[str, Any]:
        text = " ".join(text.split())[:120]
        if len(text) < 3:
            raise BookError("address")
        ask = {"tekst": text, "maksimum": "10", "token": danish.TOKEN}
        return {"addresses": danish.addresses(await self._get(f"{danish.ADDRESS}/soeg", **ask))}

    async def firms(self, area: str) -> dict[str, Any]:
        """Elselskaber og aftaler. Listen er stor, så den huskes i et døgn."""
        if area not in ("DK1", "DK2"):
            raise BookError("invalid")
        kept = self._firms.get(area)
        if kept is None or self.now - kept[0] > timedelta(days=1):
            rows = danish.companies(await self._get(f"{danish.API}/companies", region=area))
            if not rows:
                raise BookError("net")
            kept = self._firms[area] = (self.now, rows)
        return {"companies": kept[1]}

    async def use_deal(self, raw: dict[str, Any]) -> None:
        """Hent priserne først. Går det galt, bliver intet ændret."""
        new = Book(self.book.dump())
        new.set_settings({"deal": raw["deal"], "price": danish.SOURCE, "tomorrow": ""})
        if new.settings["deal"] is None:
            raise BookError("invalid")
        slots, parts = await self._deal_prices(new.settings["deal"])
        for name in ("deal", "price", "tomorrow"):  # andet kan være ændret imens
            self.book.settings[name] = new.settings[name]
        self.read_prices()
        self._got(slots, parts, random.random())
        await self.changed()

    def sources(self) -> list[dict[str, str]]:
        """Alt i Home Assistant, der har en liste med priser."""
        found = []
        for state in self.hass.states.async_all(("sensor", "binary_sensor", "event")):
            unit = str(state.attributes.get("unit_of_measurement") or "")
            if (not unit or "/" in unit) and len(self._from(state.entity_id)) >= 8:
                found.append({"id": state.entity_id, "name": state.name})
        for entry in self.hass.config_entries.async_loaded_entries("nordpool"):
            for area in entry.data.get("areas") or []:
                name = f"Nord Pool {area}"
                found.append({"id": f"{NORDPOOL}{entry.entry_id}:{area}", "name": name})
        found.sort(key=lambda r: r["name"].casefold())
        if deal := self.book.settings["deal"]:
            found.insert(0, {"id": danish.SOURCE, "name": deal["name"] or deal["supplier_name"]})
        return found

    # --- målere ----------------------------------------------------------------------------

    @callback
    def watch(self) -> None:
        wanted = {m["meter"] for m in self.book.machines.values() if m["meter"]}
        wanted |= {
            e
            for e in (self.book.settings["price"], self.book.settings["tomorrow"])
            if e and e != danish.SOURCE and not e.startswith(NORDPOOL)
        }
        if wanted != self._watched:
            self._unwatch()
            self._watched = wanted
            if wanted:
                self._stop_watch = async_track_state_change_event(self.hass, wanted, self._moved)

    @callback
    def _unwatch(self) -> None:
        if self._stop_watch:
            self._stop_watch()
        self._stop_watch = None
        self._watched = set()

    def _meter(self, entity: str) -> tuple[float | None, bool]:
        """(watt eller kWh, er det en tæller). None = måleren svarer ikke."""
        state = self.hass.states.get(entity)
        if state is None:  # lige efter en genstart. En tæller må ikke miste sin sidste stand
            return None, True
        unit = state.attributes.get("unit_of_measurement")
        total = unit in ENERGY
        try:
            value = float(state.state)
        except ValueError:  # "unavailable" og "unknown" er ikke en måling
            return None, total
        times = ENERGY.get(unit) if total else POWER.get(unit)
        return (value * times if times and math.isfinite(value) else None), total

    @callback
    def _measure(self, entity: str) -> bool:
        value, total = self._meter(entity)
        started = [
            self.book.measure(key, value, total, self.prices, self.now)
            for key, machine in self.book.machines.items()
            if machine["meter"] == entity
        ]
        return any(started)

    async def _moved(self, event: Event[EventStateChangedData]) -> None:
        entity, settings = event.data["entity_id"], self.book.settings
        if entity in (settings["price"], settings["tomorrow"]):
            self.read_prices()
            self.tell()
        if self._measure(entity):
            await self.changed()

    # --- hvert minut -----------------------------------------------------------------------

    async def _minute(self, moment: datetime) -> None:
        save = False
        for entity in {m["meter"] for m in self.book.machines.values() if m["meter"]}:
            save |= self._measure(entity)
        for key in list(self.book.machines):
            if key not in self.book.machines:
                continue  # fjernet, mens en besked blev sendt
            if run := self.book.finished(key, self.prices, self.now, self.zone):
                save = True
                await self._finished(key, run)
                if key in self.book.machines:
                    await self._odd(key)
        for key, auto, late in self.book.due(self.now):
            save = True
            await self._due(key, auto, late)
        local = self.now.astimezone(self.zone)
        if local.minute == 0 and local.hour == self.book.settings["morning"]:
            await self._morning(local)
        running = any(m["run"] for m in self.book.machines.values())
        if save or (running and local.minute % 5 == 0):
            await self.changed()
        elif running or local.minute % 15 == 0:
            self.tell()
        await self.fetch()  # spørger kun, når det er tid

    async def _finished(self, key: str, run: dict[str, Any]) -> None:
        data = {k: run[k] for k in ("name", "start", "end", "kwh", "cost")}
        self.hass.bus.async_fire(EVENT_DONE, {"machine": key, **data})
        machine = self.book.machines.get(key)
        if machine is None or not machine["tell"]:
            return
        kwh = self.number(run["kwh"])
        if run["cost"] is None:
            text = self.say("used", kwh=kwh)
        else:
            text = self.say("used_cost", kwh=kwh, cost=self.money(run["cost"]))
        await self._push(self.say("done", name=run["name"]), text, f"wattmate-{key}")

    async def _due(self, key: str, auto: bool, late: bool) -> None:
        """Planen er nået til. Start den, eller sig til."""
        if (machine := self.book.machines.get(key)) is None:
            return
        tag = f"wattmate-{key}"
        if late:
            title = self.say("late", name=machine["name"])
            await self._push(title, self.say("late_why"), tag)
            return
        cost = self.prices.cost(self.now, self.book.usual(key)["shape"])
        text = self.say("cheap") if cost is None else self.say("cost", cost=self.money(cost))
        if auto:
            if await self._start(machine["starter"]):
                if not machine["meter"] and key in self.book.machines:
                    self.book.started(key, self.prices, self.now, self.zone)
                await self._push(self.say("auto", name=machine["name"]), text, tag)
                return
            text = self.say("failed")
        actions = [] if machine["meter"] else [
            {"action": STARTED + key, "title": self.say("started")}
        ]  # fmt: skip
        await self._push(self.say("start", name=machine["name"]), text, tag, actions)

    async def _start(self, entity: str) -> bool:
        domain = entity.split(".")[0]
        state = self.hass.states.get(entity)
        if state is None or state.state == "unavailable":
            return False
        action = "press" if domain in ("button", "input_button") else "turn_on"
        try:
            await self.hass.services.async_call(
                domain, action, {"entity_id": entity}, blocking=domain != "script"
            )
        except HomeAssistantError as err:
            _LOGGER.warning("%s kunne ikke startes: %s", entity, err)
            return False
        return True

    async def _morning(self, local: datetime) -> None:
        """Dagens billigste tre timer i træk fra nu af, og den dyreste time."""
        now = local.replace(second=0, microsecond=0)
        midnight = now.replace(hour=0, minute=0) + timedelta(days=1)
        left = {k: v for k, v in self.prices.slots.items() if now <= k < midnight}
        day = Prices(left)
        best = day.best(now, [1 / 12] * 12, self.zone)
        top = max((k for k in left if k.minute == 0), key=lambda k: left[k], default=None)
        if best is None or top is None:
            return
        clock = [f"{t.astimezone(self.zone):%H:%M}" for t in (best["start"], best["end"], top)]
        title = self.say("morning", start=clock[0], end=clock[1])
        low, high = self.money(best["cost"]), self.money(left[top])
        text = self.say("morning_text", low=low, top=clock[2], high=high)
        await self._push(title, text, "wattmate-morning")

    # --- beskeder --------------------------------------------------------------------------

    async def test(self) -> int:
        return await self._push("WattMate", "⚡ ✓", "wattmate-test")

    async def _push(
        self, title: str, message: str, tag: str, actions: list[dict[str, str]] | None = None
    ) -> int:
        """Send til de valgte telefoner. Svarer med, hvor mange der fik den."""
        data: dict[str, Any] = {"tag": tag, "url": "/wattmate", "clickAction": "/wattmate"}
        if actions:
            data["actions"] = actions
        sent = 0
        for phone in self.book.settings["phones"]:
            if not self.hass.services.has_service("notify", phone):
                continue
            try:
                await self.hass.services.async_call(
                    "notify", phone, {"title": title, "message": message, "data": data}, True
                )
                sent += 1
            except HomeAssistantError as err:
                _LOGGER.warning("Beskeden til %s kunne ikke sendes: %s", phone, err)
        return sent

    async def _pressed(self, event: Event) -> None:
        action = str(event.data.get("action") or "")
        key = action.removeprefix(STARTED)
        machine = self.book.machines.get(key)
        if key == action or machine is None or machine["meter"]:
            return
        # Flere telefoner kan svare på den samme besked, men den er kun startet én gang
        for run in reversed(self.book.runs):
            if run["machine"] == key:
                if self.now - datetime.fromisoformat(run["start"]) < timedelta(minutes=30):
                    return
                break
        self.book.started(key, self.prices, self.now, self.zone)
        await self.changed()

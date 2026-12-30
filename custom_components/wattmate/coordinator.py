"""WattMate i Home Assistant: læser priser og målere, holder planerne og sender beskeder."""

from __future__ import annotations

import asyncio
import json
import logging
import math
import random
from bisect import bisect_right
from contextlib import suppress
from datetime import date, datetime, timedelta
from pathlib import Path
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

from . import (
    appliance,
    battery,
    bid,
    copies,
    cost,
    danish,
    house,
    hub,
    mates,
    post,
    problems,
    water,
)
from .book import AHEAD, APPLIANCE, Book, BookError, flat
from .book import _number as number
from .const import (
    BACKUP,
    DOMAIN,
    EVENT_BATTERY,
    EVENT_DONE,
    EVENT_ODD,
    PANEL_URL,
    SIGNAL,
    STARTED,
    STORAGE_KEY,
    STORAGE_VERSION,
)
from .left import forgotten
from .prices import QUARTER, Prices, floor, read
from .sheet import LIKELY, MAKERS, clean, fetch
from .speak import Speak
from .undo import Undo
from .usage import (
    SHOWN,
    Usage,
    big_days,
    energy_flows,
    growing,
    house_day,
    house_hours,
    merge_flows,
    overview,
    running_water,
)

_LOGGER = logging.getLogger(__name__)
NORDPOOL = "nordpool:"  # Home Assistants egen Nord Pool har ingen liste i sensoren
POWER = {"W": 1, "kW": 1000, "MW": 1_000_000}
ENERGY = {"Wh": 0.001, "kWh": 1, "MWh": 1000}
KEEP = timedelta(days=2)
USUAL = 4000 / 12  # kWh om måneden i et almindeligt hus, hvis ens eget forbrug ikke er målt
POWER_UP = 5  # sekunder, fra maskinen tændes, til den tager imod et program
ANSWER, TICK = 30, 1  # så mange gange, og med så mange sekunder imellem, bliver den spurgt
SAY = {
    "free": ("Strømmen er næsten gratis", "Power is almost free"),
    "free_below": ("Strømmen koster under 0 kr.", "Power costs less than nothing"),
    "free_row": ("{day} {time}: ned til {low} pr. kWh", "{day} {time}: down to {low} per kWh"),
    "free_today": ("I dag", "Today"),
    "free_tomorrow": ("I morgen", "Tomorrow"),
    "free_use": ("Et godt tidspunkt til {names}.", "A good time for {names}."),
    "backup": ("{machines} maskiner og {runs} kørsler", "{machines} machines and {runs} runs"),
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
    "waits": ("{name} venter", "{name} is waiting"),
    "waits_text": (
        "{program} starter kl. {start} og koster ca. {cost}.",
        "{program} starts at {start} and costs about {cost}.",
    ),
    "waits_text_free": ("{program} starter kl. {start}.", "{program} starts at {start}."),
    "began": ("{program} er i gang.", "{program} is running."),
    "empty": ("Den kan tømmes.", "It can be emptied."),
    "e_running": (
        "Den kører allerede eller venter på at starte. Stop den først.",
        "It's already running or waiting to start. Stop it first.",
    ),
    "e_remote": (
        "Luk lågen, og tryk på Fjernstart på maskinen.",
        "Close the door and press Remote Start on the machine.",
    ),
    "e_no_time": (
        "Der er ingen kendt pris, der passer. Vælg selv et tidspunkt i WattMate.",
        "No known price fits. Choose a time yourself in WattMate.",
    ),
    "tip": ("Start {name} nu", "Start {name} now"),
    "tip_text": (
        "Det er det {best}e tidspunkt i dag. Færdig ca. kl. {end}.",
        "This is the {best} time today. Done at about {end}.",
    ),
    "tip_cost": (
        "Det er {best} i dag: ca. {cost}. Færdig ca. kl. {end}.",
        "It's {best} today: about {cost}. Done at about {end}.",
    ),
    "e_offline": ("Maskinen svarer ikke.", "The machine isn't answering."),
    "cost": ("Den koster ca. {cost} nu", "It costs about {cost} now"),
    "cheap": ("Nu er det {best}", "This is the {best} time"),
    "started": ("Startet", "Started"),
    "done": ("{name} er færdig", "{name} is done"),
    "used": ("Den brugte {kwh} kWh", "It used {kwh} kWh"),
    "used_cost": ("Den brugte {kwh} kWh for {cost}", "It used {kwh} kWh for {cost}"),
    "morning": ("Billigst strøm i dag: kl. {start}-{end}", "Cheapest power today: {start}-{end}"),
    "morning_text": (
        "{low} pr. kWh. Dyrest er kl. {top} med {high}.",
        "{low} per kWh. The highest is at {top} with {high}.",
    ),
    "new_price": ("Nye tariffer fra {day}", "New rates from {day}"),
    "new_part": ("{part}: {new} pr. kWh (før {old})", "{part}: {new} per kWh (was {old})"),
    "new_month": ("Nyt abonnement på elaftalen", "New subscription price on your deal"),
    "new_month_text": ("{new} pr. måned (før {old}).", "{new} per month (was {old})."),
    "part_supplier": ("Elselskabet", "Electricity company"),
    "part_grid": ("Netselskabet", "Grid company"),
    "part_state": ("Energinet", "Energinet"),
    "part_tax": ("Elafgiften", "Electricity tax"),
    "bill": ("Elregningen bliver høj", "The electricity bill is getting high"),
    "bill_about": (
        "Måneden ser ud til at ende på ca. {cost}. Jeres grænse er {limit}.",
        "The month looks like ending at about {cost}. Your limit is {limit}.",
    ),
    "bill_over": (
        "I har brugt strøm for {cost} i denne måned. Jeres grænse er {limit}.",
        "You've used power for {cost} this month. Your limit is {limit}.",
    ),
    "flow_bill": ("{name}: Regningen bliver høj", "{name}: The bill is getting high"),
    "flow_over": (
        "Der er brugt {cost} i denne måned. Jeres grænse er {limit}.",
        "{cost} has been used this month. Your limit is {limit}.",
    ),
    "deal_gone": ("Din elaftale findes ikke længere", "Your electricity deal no longer exists"),
    "deal_gone_text": (
        "Den er ikke på listen mere, så prisen kan være forkert. Vælg den igen i WattMate.",
        "It's no longer on the list, so the price may be wrong. Choose it again in WattMate.",
    ),
    "no_price": ("WattMate mangler elprisen", "WattMate has no electricity price"),
    "no_price_text": (
        "Der er ikke kommet priser i {hours} timer, så den billigste tid kan ikke findes.",
        "No prices have arrived for {hours} hours, so the cheapest time can't be found.",
    ),
    "leak": ("Vandet løber hele natten", "The water runs all night"),
    "leak_text": (
        "{name} målte ca. {litres} liter mellem kl. 0 og 5 uden en eneste pause. Se efter et "
        "toilet, der løber, en hane eller et utæt rør.",
        "{name} measured about {litres} litres between midnight and 5 am without a single pause. "
        "Look for a running toilet, a tap or a leaking pipe.",
    ),
    "big": ("Usædvanligt stort forbrug", "Unusually high usage"),
    "big_text": (
        "{name}: {used} i går. Normalt er det {usual} om dagen.",
        "{name}: {used} yesterday. It is usually {usual} a day.",
    ),
    "litres": ("{n} liter", "{n} litres"),
    "left": ("Er {name} glemt tændt?", "Was {name} left on?"),
    "left_text": (
        "Den har kørt i {ran} timer i træk og bruger ca. {watts} W. {usual}",
        "It has been running for {ran} hours in a row and uses about {watts} W. {usual}",
    ),
    "left_usual": (
        "Den plejer højst at køre {n} timer ad gangen.",
        "It usually runs for {n} hours at most.",
    ),
    "left_one": (
        "Den plejer højst at køre en time ad gangen.",
        "It usually runs for an hour at most.",
    ),
    "left_never": ("Den plejer at være slukket.", "It is usually off."),
    "grow": ("Noget bruger mere strøm hele døgnet", "Something uses more power around the clock"),
    "grow_row": (
        "{name}: {watts} W mod {before} W for fire uger siden.",
        "{name}: {watts} W, up from {before} W four weeks ago.",
    ),
    "grow_house": ("Hele huset", "The whole house"),
    "grow_cost": ("Det koster ca. {cost} mere om året.", "That costs about {cost} more a year."),
    "grow_look": (
        "Se efter, om noget nyt er sat til eller ikke bliver slukket.",
        "Check whether something new is plugged in or isn't being switched off.",
    ),
    "water_new": ("Ny pris på vand", "New water price"),
    "water_new_text": (
        "{name}: 1 m³ koster nu {new} (før {old}), og det faste beløb er {fee} om året.",
        "{name}: 1 m³ now costs {new} (was {old}), and the fixed fee is {fee} a year.",
    ),
    "leak_note": ("{litres} liter i nat", "{litres} litres last night"),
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
    "today_green": ("Grønnest strøm {start}-{end}", "Greenest power {start}-{end}"),
    "today_co2": ("{co2} g CO₂ pr. kWh", "{co2} g CO₂ per kWh"),
    "today_price": ("{cost} pr. kWh", "{cost} per kWh"),
    "full": ("{name} er ladet til {level} %", "{name} is charged to {level}%"),
    "full_text": ("Opladningen er stoppet.", "Charging has stopped."),
    "car_short": ("{name} når ikke sit mål", "{name} won't reach its target"),
    "car_short_text": (
        "Den når ca. {level} % til {when}. WattMate lader den uden pause.",
        "It will reach about {level}% by {when}. WattMate charges it without a break.",
    ),
    "car_short_kwh": (
        "Den mangler ca. {kwh} kWh {when}. WattMate lader den uden pause.",
        "It will be about {kwh} kWh short {when}. WattMate charges it without a break.",
    ),
    "car_plug": ("Husk at sætte {name} til laderen", "Remember to plug in {name}"),
    "car_plug_text": (
        "Den skal køre {when} og mangler ca. {kwh} kWh.",
        "It leaves {when} and needs about {kwh} kWh.",
    ),
    "car_failed": ("Laderen svarer ikke", "The charger isn't answering"),
    "car_failed_text": (
        "{name} skulle lade nu, men laderen kunne ikke tændes. WattMate prøver igen.",
        "{name} should be charging now, but the charger couldn't be turned on. "
        "WattMate keeps trying.",
    ),
    "today_charge": ("{name} lader kl. {start}", "{name} charges at {start}"),
    "at_day": ("{day} kl. {time}", "{day} at {time}"),
    "saved": ("Strøm på de billigste tider", "Power at the cheapest times"),
    "trip_off": ("Planer for {names} er stoppet", "Plans for {names} are stopped"),
    "trip_auto": ("Ingen maskiner starter af sig selv", "No machines start by themselves"),
    "trip_on": ("Maskinerne må starte af sig selv igen", "Machines may start by themselves again"),
    "party": (
        "Start {name} senest kl. {time}, så den kan tømmes, før gæsterne kommer",
        "Start {name} by {time}, so it can be emptied before the guests arrive",
    ),
    "party_late": ("Tøm {name}, før gæsterne kommer", "Empty {name} before the guests arrive"),
    "use_price": ("Brug elprisen fra {name}", "Use the electricity price from {name}"),
    "use_machine": ("Følg {name}", "Follow {name}"),
    "use_limit": (
        "Kør ikke de store maskiner på samme tid",
        "Don't run the big machines at the same time",
    ),
    "v_price": ("Strømmen koster {cost} pr. kWh lige nu.", "Power costs {cost} per kWh right now."),
    "v_no_price": ("Jeg kender ikke elprisen.", "I don't know the electricity price."),
    "v_cheap": (
        "Strømmen er billigst fra kl. {start} til {end}.",
        "Power is cheapest from {start} to {end}.",
    ),
    "v_none": ("Den maskine er ikke i WattMate.", "That machine isn't in WattMate."),
    "v_runs": ("{name} kører allerede.", "{name} is already running."),
    "v_plan": ("{name} starter {when}.", "{name} starts {when}."),
    "v_now": ("Start {name} nu. Det er {best}.", "Start {name} now. It's {best}."),
    "v_best": ("{name} er {best} {when}.", "{name} is {best} {when}."),
    "v_cost": ("Det koster ca. {cost}.", "It costs about {cost}."),
    "v_starter": (
        "Jeg kan ikke selv starte {name}. Det er {best} {when}.",
        "I can't start {name} myself. It's {best} {when}.",
    ),
    "at_today": ("kl. {time}", "at {time}"),
    "at_tomorrow": ("i morgen kl. {time}", "tomorrow at {time}"),
}
BEST = {
    "": ("billigst", "cheapest"), "mix": ("bedst", "best"), "green": ("grønnest", "greenest"),
}  # fmt: skip
SENTENCES = {
    "washer": [
        "hvornår (skal|kan) (jeg|vi) (vaske [tøj]|starte vaskemaskinen)",
        "when should (i|we) (do the laundry|wash clothes|start the (washer|washing machine))",
    ],
    "dryer": [
        "hvornår (skal|kan) (jeg|vi) (tørre tøj|tørretumble|starte tørretumbleren)",
        "when should (i|we) (dry clothes|start the dryer)",
    ],
    "dishwasher": [
        "hvornår (skal|kan) (jeg|vi) (vaske op|starte (opvaskeren|opvaskemaskinen))",
        "when should (i|we) (do the dishes|start the dishwasher)",
    ],
    "car": [
        "hvornår (skal|kan) (jeg|vi) lade (bilen|elbilen)",
        "when should (i|we) charge the car",
    ],
    "price": [
        "hvad koster strømmen [(lige nu|nu)]",
        "(what is|what's) the (power|electricity) price [right now|now]",
    ],
    "cheap": [
        "hvornår er strømmen billigst [i dag]",
        "when is (power|electricity) cheapest [today]",
    ],
    "start": [
        "start {machine} når (strømmen|det) er billigst",
        "start {machine} when (power|electricity|it) is cheapest",
    ],
}
SILENT = 6  # så mange timer uden pris, før der bliver sagt noget
LIMIT = 6.0  # kW, der bliver foreslået. Så venter to store maskiner på hinanden
PLUG = 20  # klokken, hvor der ses efter, om bilen er sat til
PARTY = 17  # gæster kommer tidligst til aftensmad

# De samme som på skærmen. Andre maskiner får et lyn
ICONS = {
    "washer": "🧺", "dryer": "🌀", "dishwasher": "🍽️", "car": "🚗", "printer3d": "🖨️",
    "oven": "🍕",
}  # fmt: skip

type WattMateEntry = ConfigEntry[WattMate]


def _turned_on(event: Event[EventStateChangedData]) -> bool:
    """Blev den lige slået til? At den kommer tilbage efter en genstart, tæller ikke."""
    old, new = event.data["old_state"], event.data["new_state"]
    if old is None or new is None or "unavailable" in (old.state, new.state):
        return False
    if new.domain in ("button", "input_button"):
        return old.state != new.state
    return old.state == "off" and new.state == "on"


class WattMate:
    def __init__(self, hass: HomeAssistant, entry: WattMateEntry, version: str = "") -> None:
        self.agent = f"WattMate/{version} (+https://github.com/Sipper2901/WattMate)"
        self.hass = hass
        self.entry = entry
        self.book = Book(zone=self.zone)
        self.prices = Prices()
        self.store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self._raw: dict[datetime, float] = {}  # priser, som de kom, uden moms og tarif
        self._source: tuple[Any, ...] | None = None
        self._parts: dict[datetime, dict[str, float]] = {}  # hvad prisen består af
        # Først lidt efter en start, og ikke alle hjem på samme tid
        self._water_at = dt_util.utcnow() + timedelta(minutes=10 + 350 * random.random())
        self._again: datetime | None = None  # næste gang, der hentes fra Strømligning
        self._check: datetime | None = None  # næste gang, aftalen slås op på listen
        self.gone = 0  # så mange gange i træk er aftalen ikke fundet
        self._blank: datetime | None = None  # siden da har der ingen pris været
        self._told_blank = False
        self._firms: dict[str, tuple[datetime, list[dict[str, Any]]]] = {}
        self._fetched: dict[date, datetime] = {}  # dage hentet fra Nord Pool
        self.seen: Book | None = None  # en backup, der er set, men ikke valgt endnu
        self._watched: set[str] = set()
        self._operating: dict[str, list[str]] = {}
        self._loaded: dict[str, list[str]] = {}
        self._sun: dict[datetime, float] = {}  # kWh fra solcellerne i hver time
        self.speak = Speak(
            hass, "WattMate", SENTENCES, self.spoken, lambda: self.book.settings["voice"]
        )
        self._co2: dict[datetime, float] = {}  # gram CO₂ pr. kWh i hvert kvarter
        self._place = ""  # det elnet, prognosen er hentet for
        self._green: datetime | None = None  # næste gang, prognosen hentes
        self._night: date | None = None  # den dag, der sidst er set efter vand
        self._billed: date | None = None  # og efter regningen
        self._energy = ""  # husets måler fra Home Assistants energi-overblik
        self._stop_watch: CALLBACK_TYPE | None = None
        self.usage = Usage(hass)
        self.regrets = Undo(lambda: self.book, ("machines", "runs", "saved"))
        self.battery: dict[str, Any] | None = None  # planen for husbatteriet
        self._doing = ""  # det, batteriet sidst blev bedt om
        self._usual: tuple[date, dict[int, float]] | None = None  # husets forbrug på en dag
        self._sheets: dict[str, datetime] = {}  # hvornår modellens datablad må søges igen
        self._mute: set[str] = set()  # ladere, der er sagt til om, fordi de ikke svarer
        self._ticked: datetime | None = None  # sidste gang, ladeplanen blev set efter
        self._plugged: date | None = None  # den dag, der sidst er set efter bilens stik
        self._starting: set[str] = set()  # maskiner, der er ved at blive sat i gang

    async def load(self) -> None:
        self.book = Book(await self.store.async_load(), self.zone)
        self.watch()
        self.read_prices()
        self.read_levels()
        self.plan_cars()
        self.speak.listen()
        self.entry.async_on_unload(self.speak.stop)
        problems.Problems(self.hass, self.entry, self.problems)
        self.entry.async_on_unload(self._unwatch)
        self.entry.async_on_unload(async_track_time_change(self.hass, self._minute, second=0))
        self.entry.async_on_unload(
            self.hass.bus.async_listen("mobile_app_notification_action", self._pressed)
        )
        self.entry.async_on_unload(async_dispatcher_connect(self.hass, mates.APPS, self._mates))
        self.entry.async_create_background_task(self.hass, self.find_house(), "wattmate house")
        # Nettet må ikke forsinke Home Assistants start
        self.entry.async_create_background_task(self.hass, self.fetch(), "wattmate prices")
        self._look_up()

    @property
    def now(self) -> datetime:
        return dt_util.utcnow()

    @property
    def zone(self):
        return dt_util.get_default_time_zone()

    def public(self) -> dict[str, Any]:
        data = self.book.public(self.prices, self.now, self.zone)
        data["mates"] = mates.apps(self.hass, DOMAIN)
        data["house"] = self.house
        data["battery"] = self.battery
        data["free"] = self.free_times()
        data["free_to"] = self.free_to
        data["grid"] = self.grid  # kun i Danmark kan den grønneste tid vælges
        chosen = self.book.settings["house"]
        data["guess"] = "" if chosen or data["house"] else house.guess(self.hass)
        for row in data["machines"]:
            if row["starter"]:
                row["control"] = control = self.control(self.book.machines[row["id"]])
                # Tiderne til knapperne, for det program, der står på maskinen
                program = row["program"] or control["program"] or ""
                offer = self.offer(row["id"], program, -1, None)
                row["guide"] = {
                    p: {k: v for k, v in self.book.usual(row["id"], p).items() if k != "shape"}
                    for p in control["programs"]
                }
                row["quick"] = {
                    k: offer[k] for k in ("hours", "kwh", "now", "co2", "end", "best", "parts")
                }
        used = {m["starter"] for m in data["machines"]}
        data["found"] = [
            {**r, "control": appliance.status(self.hass, r["id"])}
            for r in appliance.found(self.hass)
            if r["id"] not in used
        ]
        if self.book.settings["price"] == danish.SOURCE:
            for row in data["hours"]:
                row["parts"] = self._hour_parts(datetime.fromisoformat(row["start"]))
            data["gone"] = self.gone > 1
            data["change"] = self._change()
        return data

    @property
    def house(self) -> str:
        """Måleren for hele huset. Tom = ingen kendt, eller den skal ikke vises."""
        chosen = self.book.settings["house"]
        return "" if chosen == "-" else chosen or self._energy

    async def find_house(self) -> None:
        try:
            found = await house.from_energy(self.hass)
            sun = await house.forecast(self.hass)
        except Exception:  # energi-overblikket må ikke kunne vælte os
            _LOGGER.debug("Energi-overblikket kunne ikke læses", exc_info=True)
            return
        hours: dict[datetime, float] = {}
        for when, energy in sun.items():
            if (at := dt_util.parse_datetime(when)) and at.tzinfo:
                hour = dt_util.as_utc(at).replace(minute=0, second=0, microsecond=0)
                hours[hour] = hours.get(hour, 0) + energy / 1000
        if found != self._energy or hours != self._sun:
            self._energy, self._sun = found, hours
            self._use()
            self.tell()

    def _left_over(self) -> dict[datetime, float]:
        """Solstrøm til overs i hvert kvarter, når huset har fået det, det altid bruger."""
        if not self.book.settings["solar"]:
            return {}
        base = self.book.settings["base"] / 4000
        return {
            hour + QUARTER * i: energy / 4 - base
            for hour, energy in self._sun.items()
            if energy / 4 > base
            for i in range(4)
        }

    @callback
    def read_levels(self) -> None:
        """Hvor meget strøm der er på elbilerne lige nu."""
        levels = {}
        for key, machine in self.book.machines.items():
            state = self.hass.states.get(machine["battery"]) if machine["battery"] else None
            try:
                level = float(state.state) if state else None
            except ValueError:
                continue
            if level is not None and 0 <= level <= 100:
                levels[key] = level
        self.book.levels = levels

    async def _charged(self, key: str) -> None:
        """Er bilen nået til sit mål, så stop. Kun når det var WattMate, der startede den."""
        machine, level = self.book.machines[key], self.book.levels.get(key)
        if not machine["charging"] or level is None or level < machine["target"]:
            return
        machine["charging"] = False
        starter = machine["starter"]
        if starter.split(".")[0] in ("switch", "input_boolean"):
            try:
                await self._call(starter.split(".")[0], "turn_off", {"entity_id": starter})
            except BookError:  # den lader stadig, så prøv igen, næste gang batteriet melder sig
                machine["charging"] = True
                return
            if machine["drive"]:
                self.book.charging(key, False, self.prices, self.now, self.zone)
            text = self.say("full_text")
        else:
            text = "WattMate"
        if machine["tell"]:
            title = self.say("full", name=machine["name"], level=round(level))
            await self._push(title, text, f"wattmate-{key}")
        await self.changed()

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
        best = BEST[self.book.settings["green"] if self.prices.co2 else ""][0 if danish else 1]
        return SAY[key][0 if danish else 1].format(**{"best": best, **values})

    def number(self, value: float, digits: int = 2) -> str:
        text = f"{value:.{digits}f}"
        danish = (self.hass.config.language or "en").startswith("da")
        return text.replace(".", ",") if danish else text

    def money(self, value: float, digits: int = 2) -> str:
        currency = self.hass.config.currency
        return f"{self.number(value, digits)} {'kr.' if currency == 'DKK' else currency}"

    def problems(self) -> problems.Found:
        """Det, der er galt lige nu, til Reparationer."""
        settings = self.book.settings
        out = problems.phones(self.hass, settings["phones"])
        if settings["price"] and self.prices.at(self.now) is None:
            out["price"] = (SILENT, {"hours": str(SILENT)})
        if self.gone > 1 and settings["deal"]:
            out["deal"] = (
                0,
                {"name": settings["deal"]["name"] or settings["deal"]["supplier_name"]},
            )
        if settings["green"] and floor(self.now) not in self._co2:
            out["green"] = (problems.DAY, {})
        for machine in self.book.machines.values():
            for entity in self._chosen(machine):
                out |= problems.entity(self.hass, "thing", machine["name"], entity)
        return out

    @staticmethod
    def _chosen(machine: dict[str, Any]) -> list[str]:
        """Enhederne, der er valgt til en maskine. En fra Home Connect er en enhed uden entity."""
        found = [machine[k] for k in ("meter", "starter", "battery", "chooser", "trigger")]
        return [e for e in found if e and not e.startswith(APPLIANCE)]

    async def save_backup(self) -> Path:
        """Til den samlede backup af alle Mate-apps."""
        return await copies.save(self.hass, DOMAIN, BACKUP, self.book.dump())

    async def _open_backup(self, path: Path) -> Book:
        data = await copies.load(self.hass, path, DOMAIN, BACKUP)
        try:
            return Book.restore(data, self.zone)
        except BookError as err:
            raise copies.CopyError(str(err)) from err

    async def look_backup(self, path: Path) -> str:
        book = await self._open_backup(path)
        return self.say("backup", machines=len(book.machines), runs=len(book.runs))

    async def use_backup(self, path: Path) -> bool:
        self.seen = await self._open_backup(path)
        await self.use_import(True)
        return True

    async def use_import(self, replace: bool) -> None:
        """Hent den backup, der lige er set."""
        if self.seen is None:
            raise BookError("gone")
        if replace:
            self.seen.go_on(self.book)
            self.book = self.seen
        else:
            self.book.add_missing(self.seen)
        self.seen = None
        await self.changed()

    async def changed(self) -> None:
        """Gem, og fortæl det til skærme og enheder."""
        self.regrets.seal()
        self.watch()
        self.read_prices()
        self.read_levels()
        self.plan_cars()
        self.plan_battery()
        self.speak.listen()
        await self.store.async_save(self.book.dump())
        self.tell()
        self._look_up()
        await self.fetch()

    @callback
    def _look_up(self) -> None:
        """Find databladet for de maskiner, der selv melder deres model, og som mangler det."""
        for key, machine in self.book.machines.items():
            if machine["kind"] not in LIKELY or not machine["starter"]:
                continue
            known = self.control(machine)
            model = clean(known["model"])
            if not model or known["maker"].casefold() not in MAKERS:
                continue
            if (machine["sheet"] or {}).get("model") == model:
                continue
            if self.now < self._sheets.get(model, self.now):
                continue
            self._sheets[model] = self.now + timedelta(days=1)
            self.entry.async_create_background_task(
                self.hass, self._sheet(key, model, machine["kind"]), "wattmate model"
            )

    async def _sheet(self, key: str, model: str, kind: str) -> None:
        try:
            found = await fetch(self.hass, model, kind)
        except (aiohttp.ClientError, TimeoutError):
            self._sheets[model] = self.now + timedelta(hours=1)
            return
        if found and key in self.book.machines:
            self.book.save_sheet(key, model, found)
            await self.store.async_save(self.book.dump())
            self.tell()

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
                night=self.for_night,
                counts=self.counts,
                best=self.best,
                setup=self.setup,
                use_setup=self.use_setup,
                saved=self.for_saved,
                trip=self.trip,
                party=self.party,
                backup=self.save_backup,
                look_backup=self.look_backup,
                find=self.find,
                week=self.week,
                undo=self.undo,
                use_backup=self.use_backup,
            )
        )

    @callback
    def _mates(self) -> None:
        async_dispatcher_send(self.hass, SIGNAL)

    def for_night(self) -> list[dict[str, Any]]:
        """Maskinerne, der er planlagt til i nat, så man kan nå at fylde dem."""
        return [
            {"icon": r["icon"], "text": r["text"],
             "note": f"{datetime.fromisoformat(r['when']).astimezone(self.zone):%H:%M}"}
            for r in self.for_today()
            if r.get("when")
        ]  # fmt: skip

    def for_today(self) -> list[dict[str, Any]]:
        now, rows = self.now, []
        local = now.astimezone(self.zone)
        midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        for key, machine in self.book.machines.items():
            row = {
                "id": key,
                "icon": ICONS.get(machine["kind"], "⚡"),
                "url": f"/{PANEL_URL}",
                "entities": self.entities(machine),
                "name": machine["name"],
            }
            if machine["odd"]:
                more = machine["odd"]["more"]
                text = self.say("odd", name=machine["name"])
                rows.append({**row, "id": f"{key}:odd", "text": text, "level": "now",
                             "note": f"+{more} %"})  # fmt: skip
            if machine["run"] or self.runs(machine):
                text = self.say("today_run", name=machine["name"])
                rows.append({**row, "text": text, "level": "running"})
            elif found := self.book.charges.get(key):
                if found["parts"] and not self.book.paused:
                    start = found["parts"][0]["start"]
                    if start < midnight + timedelta(hours=6):
                        clock = f"{start.astimezone(self.zone):%H:%M}"
                        text = self.say("today_charge", name=machine["name"], start=clock)
                        rows.append({**row, "text": text, "level": "today",
                                     "when": start.isoformat()})  # fmt: skip
            elif plan := machine["plan"]:
                if datetime.fromisoformat(plan["start"]) < midnight + timedelta(hours=6):
                    say = "today_plan" if plan["auto"] else "today_tell"
                    text = self.say(say, name=machine["name"])
                    rows.append({**row, "text": text, "level": "today", "when": plan["start"]})
        for entity, leak in self.book.leaks.items():
            note = self.say("leak_note", litres=leak["litres"])
            rows.append(
                {
                    "id": f"{entity}:leak",
                    "icon": "💧",
                    "text": self.say("leak"),
                    "note": note,
                    "level": "now",
                    "url": f"/{PANEL_URL}",
                    "entities": [entity],
                }
            )
        if clean := self.greenest(local):
            clock = [f"{clean[k].astimezone(self.zone):%H:%M}" for k in ("start", "end")]
            rows.append(
                {
                    "id": "green",
                    "icon": "🌿",
                    "text": self.say("today_green", start=clock[0], end=clock[1]),
                    "note": self.say("today_co2", co2=round(clean["co2"])),
                    "level": "info",
                    "url": f"/{PANEL_URL}",
                }
            )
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

    def find(self) -> list[dict[str, Any]]:
        """Alt, man kan søge i fra ✨-menuen."""
        url, zone = f"/{PANEL_URL}", self.zone
        rows = [
            {"icon": ICONS.get(m["kind"], "⚡"), "text": m["name"], "url": url}
            for m in self.book.machines.values()
        ]
        rows += [{"icon": "🔌", "text": m["name"], "url": url} for m in self.book.settings["meters"]
                 if m["name"]]  # fmt: skip
        for run in reversed(self.book.runs):
            start = datetime.fromisoformat(run["start"]).astimezone(zone)
            cost = "" if run["cost"] is None else f" · {self.money(run['cost'])}"
            rows.append({"icon": ICONS.get(run["kind"], "⚡"), "text": run["name"], "url": url,
                         "note": f"{start:%d.%m.%Y %H:%M}{cost}"})  # fmt: skip
        return rows

    def week(self) -> list[dict[str, Any]]:
        """Planer, næsten gratis strøm og nye tariffer, til ugens overblik."""
        rows = []
        for machine in self.book.machines.values():
            if plan := machine["plan"]:
                start = datetime.fromisoformat(plan["start"]).astimezone(self.zone)
                rows.append({"icon": ICONS.get(machine["kind"], "⚡"), "text": machine["name"],
                             "day": f"{start:%Y-%m-%d}", "time": f"{start:%H:%M}"})  # fmt: skip
        for row in self.free_times():
            start = datetime.fromisoformat(row["start"]).astimezone(self.zone)
            rows.append({"icon": "⚡", "text": self.say("free"), "day": f"{start:%Y-%m-%d}",
                         "time": f"{start:%H:%M}"})  # fmt: skip
        if change := self._change():
            day = date.fromisoformat(change["day"])
            text = self.say("new_price", day=f"{day.day}/{day.month}")
            rows.append({"icon": "🧾", "text": text, "day": change["day"]})
        return rows

    async def undo(self, key: Any) -> bool:
        """Læg det, der lige blev slettet, tilbage."""
        if not self.regrets.use(key):
            return False
        await self.changed()
        return True

    def for_saved(self) -> list[dict[str, Any]]:
        month = self.now.astimezone(self.zone).strftime("%Y-%m")
        this = self.book.saved.get(month, [0, 0])
        year = [r for m, r in self.book.saved.items() if m[:4] == month[:4]]
        return [
            {
                "id": "power",
                "icon": "⚡",
                "text": self.say("saved"),
                "month": round(sum(this), 2),
                "year": round(sum(sum(r) for r in year), 2),
                "guess": any(r[1] for r in year),
            }
        ]

    async def trip(self, on: bool, back: date | None = None) -> list[str]:
        """Ingen er hjemme til at fylde eller tømme en maskine."""
        self.book.paused = on
        if not on:
            await self.changed()
            return (
                [self.say("trip_on")] if any(m["auto"] for m in self.book.machines.values()) else []
            )
        names = []
        for key, machine in list(self.book.machines.items()):
            if machine["plan"]:
                names.append(machine["name"])
                try:
                    if machine["starter"]:
                        await self.halt(key)
                    else:
                        self.book.cancel(key)
                except BookError:
                    self.book.cancel(key)
        await self.changed()
        did = [self.say("trip_off", names=", ".join(names))] if names else []
        if any(m["auto"] for m in self.book.machines.values()):
            did.append(self.say("trip_auto"))
        return did

    def party(self, data: dict[str, Any]) -> list[str]:
        """Opvaskemaskinen skal være tom, når gæsternes tallerkener kommer."""
        local, lines = self.now.astimezone(self.zone), []
        for key, machine in self.book.machines.items():
            if machine["kind"] != "dishwasher":
                continue
            length = timedelta(hours=self.book.usual(key)["hours"] + 0.5)
            last = local.replace(hour=PARTY, minute=0, second=0, microsecond=0) - length
            if machine["run"] or self.runs(machine) or last <= local:
                lines.append(self.say("party_late", name=machine["name"]))
            else:
                last -= timedelta(minutes=last.minute % 15)
                lines.append(self.say("party", name=machine["name"], time=f"{last:%H:%M}"))
        return lines

    # --- kom i gang ------------------------------------------------------------------------

    def _own(self) -> list[dict[str, Any]]:
        used = {m["starter"] for m in self.book.machines.values()}
        return [r for r in appliance.found(self.hass) if r["id"] not in used]

    def setup(self) -> list[dict[str, Any]]:
        """Det, WattMate selv har fundet i Home Assistant."""
        settings, rows = self.book.settings, []
        if settings["price"]:
            rows.append({"id": "price", "icon": "⚡", "text": "", "done": True})
        elif sources := self.sources():
            text = self.say("use_price", name=sources[0]["name"])
            rows.append({"id": "price", "icon": "⚡", "text": text, "done": False,
                         "value": sources[0]["id"]})  # fmt: skip
        for row in self._own():
            text = self.say("use_machine", name=row["name"])
            icon = ICONS.get(row["kind"], "⚡")
            rows.append({"id": row["id"], "icon": icon, "text": text, "done": False, "value": row})
        if sum(1 for m in self.book.machines.values() if m["starter"] or m["daily"]) > 1:
            done = bool(settings["limit"])
            rows.append({"id": "limit", "icon": "🔌", "text": self.say("use_limit"), "done": done})
        danish = (self.hass.config.language or "en").startswith("da")
        return [*rows, *hub.setup_rows(self.hass, danish, {"phones": settings["phones"]})]

    async def use_setup(self, ids: list[str]) -> None:
        for row in self.setup():
            if row["done"] or row["id"] not in ids:
                continue
            if row["id"] == "price":
                self.book.set_settings({"price": row["value"]})
            elif row["id"] == "phones":
                self.book.set_settings({"phones": row["value"]})
            elif row["id"] == "limit":
                self.book.set_settings({"limit": LIMIT})
            else:
                found = row["value"]
                new = {"kind": found["kind"], "name": found["name"], "starter": found["id"]}
                with suppress(BookError):  # der er ikke plads til flere, men resten skal med
                    self.book.save_machine({**new, "tell": True})
        await self.changed()

    # --- stemme ----------------------------------------------------------------------------

    def _when(self, at: datetime) -> str:
        local, now = at.astimezone(self.zone), self.now.astimezone(self.zone)
        ahead, clock = (local.date() - now.date()).days, f"{local:%H:%M}"
        if ahead > 1:
            return self.say("at_day", day=f"{local.day}/{local.month}", time=clock)
        return self.say("at_tomorrow" if ahead else "at_today", time=clock)

    async def spoken(self, what: str, slots: dict[str, str]) -> str:
        if what == "price":
            price = self.prices.at(self.now)
            return self.say("v_no_price") if price is None else self.say(
                "v_price", cost=self.money(price)
            )  # fmt: skip
        if what == "cheap":
            best = self.cheapest(self.now.astimezone(self.zone))
            if best is None:
                return self.say("v_no_price")
            clock = [f"{best[k].astimezone(self.zone):%H:%M}" for k in ("start", "end")]
            return self.say("v_cheap", start=clock[0], end=clock[1])
        rows = self.book.machines.items()
        if what == "start":
            wanted = slots.get("machine", "").casefold()
            # "vaskemaskinen" er også "Vaskemaskine"
            names = [(k, m, m["name"].casefold()) for k, m in rows]
            found = [
                (k, m) for k, m, n in names if wanted and (wanted.startswith(n) or wanted in n)
            ]
        else:
            found = [(k, m) for k, m in rows if m["kind"] == what]
        if not found:
            return self.say("v_none")
        key, machine = found[0]
        name = machine["name"]
        if machine["run"] or self.runs(machine):
            return self.say("v_runs", name=name)
        if machine["plan"]:
            at = datetime.fromisoformat(machine["plan"]["start"])
            return self.say("v_plan", name=name, when=self._when(at))
        best = self.book.best(key, self.prices, self.now, self.zone)
        if best is None:
            return self.say("e_no_time")
        when, cost = self._when(best["start"]), self.say("v_cost", cost=self.money(best["cost"]))
        if what == "start":
            if not machine["starter"]:
                return self.say("v_starter", name=name, when=when)
            try:
                answer = await self.begin(key, "", best["start"])
            except BookError as err:
                why = f"e_{err}"
                return self.say(why if why in SAY else "failed")
            if answer["start"] is None:
                return f"{self.say('auto', name=name)}."
            return f"{self.say('v_plan', name=name, when=when)} {cost}"
        if best["start"] - self.now < timedelta(minutes=15):
            return f"{self.say('v_now', name=name)} {cost}"
        return f"{self.say('v_best', name=name, when=when)} {cost}"

    def entities(self, machine: dict[str, Any]) -> list[str]:
        """Det i Home Assistant, der hører til maskinen."""
        starter = machine["starter"]
        if starter.startswith(APPLIANCE):
            starter = appliance.parts(self.hass, starter).get("state", "")
        return [e for e in (machine["meter"], starter) if e]

    def control(self, machine: dict[str, Any]) -> dict[str, Any]:
        """Det, skærmen skal bruge for at starte maskinen, uanset mærke."""
        if machine["starter"].startswith(APPLIANCE):
            return appliance.status(self.hass, machine["starter"])
        return appliance.plain(self.hass, machine)

    def runs(self, machine: dict[str, Any]) -> bool:
        return bool(machine["starter"]) and self.control(machine)["state"] in ("run", "pause")

    def cheapest(self, local: datetime) -> dict[str, Any] | None:
        """De billigste tre timer i træk i resten af dagen."""
        midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return self.prices.best(local, [1 / 12] * 12, self.zone, until=dt_util.as_utc(midnight))

    def greenest(self, local: datetime) -> dict[str, Any] | None:
        """De tre timer med mindst CO₂ i resten af dagen, hvis det er valgt og værd at vente på."""
        if not self.book.settings["green"]:
            return None
        midnight = (local + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        shape = [1 / 12] * 12
        green = Prices(self.prices.slots, co2=self._co2).beside({}, 0, "green")
        best = green.best(local, shape, self.zone, until=dt_util.as_utc(midnight))
        gram = green.grams(best["start"], shape) if best else None
        if best is None or gram is None or not green.varies(local, self.zone):
            return None
        return {**best, "co2": gram}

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
        room = self.book.beside("", self.prices, self.now)  # vores egne maskiner har også planer
        found = room.best(after, shape, self.zone, until=data.get("before"))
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
                "entities": self.entities(machine),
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
        # Et nyt navn eller abonnement ændrer ikke prisen pr. kWh, så dér beholdes priserne
        deal = settings["deal"] or {}
        key = (*source, *(deal.get(k) for k in ("supplier", "product", "own", "extra")))
        if key != self._source:
            self._source, self._raw, self._fetched = key, {}, {}
            self.gone, self._check = 0, None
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
        slots = {k: full(v, k, self.zone) for k, v in self._raw.items()}
        settings = self.book.settings
        limits = settings["cheap_to"], settings["dear_from"]
        self._co2 = {k: v for k, v in self._co2.items() if k >= old}
        co2 = self._co2 if settings["green"] else {}
        self.prices = Prices(slots, self._left_over(), settings["sell"], limits, co2)

    async def fetch(self) -> None:
        """Hent dagens og morgendagens priser, når de ikke kommer fra en sensor."""
        await self._fetch_co2()
        source = self.book.settings["price"]
        if source == danish.SOURCE:
            await self._fetch_deal()
            await self._check_deal()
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
            except Exception as err:  # en andens integration må ikke stoppe os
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

    # --- grøn strøm ------------------------------------------------------------------------

    @property
    def grid(self) -> str:
        """DK1 eller DK2. Tom = ikke i Danmark, og så kender vi ingen prognose."""
        source = self.book.settings["price"]
        if source.startswith(NORDPOOL):
            area = source.rpartition(":")[2]
            return area if area in ("DK1", "DK2") else ""
        place = self.hass.config.latitude, self.hass.config.longitude
        if self.hass.config.country not in (None, "DK") or not danish.inside(*place):
            return ""
        return danish.area(*place)

    async def _fetch_co2(self) -> None:
        """Energinets prognose for resten af i dag og i morgen. Kun når grøn strøm er valgt."""
        place = self.grid if self.book.settings["green"] else ""
        if place != self._place:
            self._place, self._green, self._co2 = place, None, {}
            self._use()
        if not place or (self._green and self.now < self._green):
            return
        spread = random.random()
        self._green = self.now + timedelta(minutes=15 + 10 * spread)
        start = floor(self.now) - timedelta(hours=1)
        ask = {
            "start": f"{start:%Y-%m-%dT%H:%M}",
            "timezone": "utc",
            "filter": json.dumps({"PriceArea": [place]}),
            "limit": "1000",
        }
        try:
            found = danish.co2(await self._get(danish.GREEN, **ask), place)
        except BookError as err:
            if str(err) == "busy":
                self._green = self.now + timedelta(hours=1 + spread)
            _LOGGER.debug("CO₂-prognosen kunne ikke hentes: %s", err)
            return
        if not found or place != self._place:
            return
        self._green = self.now + timedelta(minutes=50 + 20 * spread)
        self._co2.update(found)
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

    async def _ask_water(self, tool: str, **what: str) -> dict[str, Any]:
        """Spørg Vandrapport.dk. Tomt, hvis adressen ikke findes."""
        try:
            async with async_get_clientsession(self.hass).post(
                water.API,
                json=water.ask(tool, **what),
                headers={
                    "User-Agent": self.agent,
                    "Accept": "application/json, text/event-stream",
                },
                timeout=aiohttp.ClientTimeout(total=40),
            ) as answer:
                if answer.status == 429:
                    raise BookError("busy")
                if answer.status != 200:
                    raise BookError("net")
                return water.answer(await answer.text())
        except BookError:
            raise
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise BookError("net") from err

    async def water_price(self, address: str | None) -> dict[str, Any]:
        """Vandprisen på den valgte adresse eller på hjemmets sted i Home Assistant."""
        if address and not danish.UUID.match(address):
            raise BookError("invalid")
        if not address:
            place = self.hass.config.latitude, self.hass.config.longitude
            if not danish.inside(*place):
                raise BookError("home")
            # Rundet til ca. 100 meter. Naboen får vand fra det samme værk
            lat, lon = (round(x, 3) for x in place)
            # Kun adresser: det nærmeste kan ellers være en bænk eller en butik uden husnummer
            ask = {"lat": lat, "lon": lon, "zoom": 18, "layer": "address", "format": "jsonv2"}
            text = water.house(await self._get(water.NEAR, **ask))
            hits = await self._ask_water("find_address", text=text) if text else {}
            if not (address := water.first(hits)):
                raise BookError("home")
        found = water.prices(await self._ask_water("address_report", id=address))
        if not found["prices"]:
            raise BookError("noprice")
        return {**found, "id": found["id"] or address}

    async def _follow_water(self) -> None:
        """Slå vandprisen op igen en gang om ugen, og sig til, når den er ændret."""
        if self.now < self._water_at:
            return
        self._water_at = self.now + timedelta(days=7, hours=random.random() * 12)
        for ident, old in [(f["id"], f.get("source")) for f in self.book.settings["flows"]]:
            if not old:
                continue
            try:
                found = await self.water_price(old["id"])
            except BookError as err:
                if str(err) != "noprice":  # nettet er nede, så der prøves igen i morgen
                    self._water_at = self.now + timedelta(days=1, hours=random.random())
                _LOGGER.debug("Vandprisen kunne ikke hentes: %s", err)
                continue
            new = next(
                (
                    p
                    for p in found["prices"]
                    if (p["name"], p["area"]) == (old["name"], old["area"])
                ),
                None,
            )
            flow = next((f for f in self.book.settings["flows"] if f["id"] == ident), None)
            if not new or not flow or flow.get("source") != old:  # den kan være rettet imens
                continue
            if (new["price"], new["fee"]) == (old["price"], old["fee"]):
                continue
            # Et fast beløb for spildevand kan være lagt oveni, så kun ændringen kommer med
            fee = max(0.0, round((flow["fee"] or 0) + new["fee"] - old["fee"], 2))
            source = {**old, "price": new["price"], "fee": new["fee"]}
            flow.update(price=new["price"], fee=fee, source=source)
            await self.changed()
            text = self.say(
                "water_new_text",
                name=new["name"],
                old=self.money(old["price"]),
                new=self.money(new["price"]),
                fee=self.money(new["fee"]),
            )
            await self._push(self.say("water_new"), text, f"wattmate-water-{ident}")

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
            before = self.book.rates
            self._got(slots, parts, spread)
            if self.book.rates is not before:
                await self.store.async_save(self.book.dump())
            self.tell()
            await self._tell_change()

    def _change(self) -> dict[str, Any] | None:
        """Nye tariffer eller afgifter i morgen, i dag eller i går."""
        today = self.now.astimezone(self.zone).date()
        for ahead in (1, 0):
            day = today + timedelta(days=ahead)
            if found := danish.changes(self._parts, day, self.zone):
                return {"day": day.isoformat(), "parts": found}
        return None

    async def _tell_change(self) -> None:
        change = self._change()
        if change is None or change["day"] <= self.book.news:
            return
        self.book.news = change["day"]
        await self.store.async_save(self.book.dump())
        day = date.fromisoformat(change["day"])
        lines = [
            self.say(
                "new_part", part=self.say(f"part_{k}"), old=self.money(a, 3), new=self.money(b, 3)
            )
            for k, (a, b) in change["parts"].items()
        ]
        title = self.say("new_price", day=f"{day.day}/{day.month}")
        await self._push(title, "\n".join(lines), "wattmate-tariff")

    async def _check_deal(self) -> None:
        """Slå aftalen op én gang i døgnet: findes den endnu, og hvad koster abonnementet?"""
        deal = self.book.settings["deal"]
        if not deal or (self._check and self.now < self._check):
            return
        self._check = self.now + timedelta(hours=1 + random.random())
        try:
            grids = danish.suppliers(await self._get(f"{danish.API}/suppliers"))
            if not grids:
                return
            grid = next((g for g in grids if g["id"] == deal["supplier"]), None)
            found = None
            if grid and deal["product"]:
                firms = (await self.firms(grid["area"]))["companies"]
                rows = ((c, p) for c in firms for p in c["products"])
                found = next(((c, p) for c, p in rows if p["id"] == deal["product"]), None)
        except BookError as err:
            _LOGGER.debug("Aftalen kunne ikke slås op: %s", err)
            return
        if deal != self.book.settings["deal"]:
            return  # skiftet imens
        if grid is None or (deal["product"] and found is None):
            # Et hul i listen må ikke give falsk alarm, så der spørges igen om en time
            self._firms.clear()
            self.gone += 1
            if self.gone == 2:
                self.tell()
                await self._push(self.say("deal_gone"), self.say("deal_gone_text"), "wattmate-deal")
            if self.gone > 1:
                self._check = self.now + timedelta(days=1)
            return
        self.gone, self._check = 0, self.now + timedelta(days=1, hours=random.random())
        new = {**deal, "supplier_name": grid["name"]}
        if found:
            firm, product = found
            name = f"{firm['name']} - {product['name']}"
            new.update(name=name, monthly=product["monthly"])
        if new == deal:
            return
        self.book.settings["deal"] = new
        await self.store.async_save(self.book.dump())
        self.tell()
        if new["monthly"] != deal["monthly"]:
            costs = {"old": self.money(deal["monthly"]), "new": self.money(new["monthly"])}
            text = self.say("new_month_text", **costs)
            await self._push(self.say("new_month"), text, "wattmate-monthly")

    async def _water(self, local: datetime) -> None:
        """Løb vandet hele natten? Ses der efter kl. 6.10, når natten er gjort op."""
        if self._night == local.date() or not 370 <= local.hour * 60 + local.minute < 12 * 60:
            return
        self._night = local.date()
        try:
            found = await running_water(self.usage, self.book.settings, local)
            big = await big_days(self.usage, self.book.settings, local)
        except Exception:  # statistikken må ikke kunne vælte os
            _LOGGER.warning("Nattens vand kunne ikke læses", exc_info=True)
            return
        today = local.date().isoformat()
        if big and self.book.big != today:  # heller ikke igen efter en genstart
            self.book.big = today
            await self.changed()
        else:
            big = []
        for entity, name, kind, *amounts in big:
            used, usual = (
                self.say("litres", n=round(n * 1000)) if kind == "water" else f"{round(n)} kWh"
                for n in amounts
            )
            text = self.say("big_text", name=name, used=used, usual=usual)
            await self._push(self.say("big"), text, f"wattmate-big-{entity}")
        await self._grown(local)
        before = json.dumps(self.book.leaks)
        for entity in list(self.book.leaks):
            if entity not in found:  # der bliver ikke set efter den mere
                del self.book.leaks[entity]
        for entity, (name, litres) in found.items():
            if litres is not None and self.book.leak(entity, litres, local.date()):
                text = self.say("leak_text", name=name, litres=round(litres))
                await self._push(self.say("leak"), text, f"wattmate-leak-{entity}")
        if before != json.dumps(self.book.leaks):
            await self.changed()

    async def _left(self, local: datetime) -> None:
        """Har noget kørt meget længere, end det plejer? Hver gang siges én gang."""
        if not self.book.settings["left"]:
            return
        try:
            found = await forgotten(self.usage, self.book.settings, local)
        except Exception:  # statistikken må ikke kunne vælte os
            _LOGGER.warning("Det, der er glemt tændt, kunne ikke læses", exc_info=True)
            return
        told = self.book.left
        self.book.left = {k: row["start"] for k, row in found.items()}
        if told != self.book.left:
            await self.changed()
        for key, row in found.items():
            if told.get(key) == row["start"]:
                continue
            n = row["usual"]
            usual = self.say("left_usual" if n > 1 else "left_one" if n else "left_never", n=n)
            text = self.say("left_text", ran=row["ran"], watts=row["watts"], usual=usual)
            await self._push(self.say("left", name=row["name"]), text, f"wattmate-left-{key}")

    async def _grown(self, local: datetime) -> None:
        """Bliver der brugt mere hele døgnet end for fire uger siden?"""
        if not self.book.settings["grow"]:
            return
        try:
            found = await growing(self.usage, self.book.settings, self.house, local)
        except Exception:  # statistikken må ikke kunne vælte os
            _LOGGER.warning("Forbruget hele døgnet kunne ikke læses", exc_info=True)
            return
        told = dict(self.book.grown)
        new = self.book.more_always(found, local.date())
        if told != self.book.grown:
            await self.changed()
        if not new:
            return
        rows = [
            self.say(
                "grow_row",
                name=found[k][0] or self.say("grow_house"),
                watts=round(found[k][1]),
                before=round(found[k][2]),
            )
            for k in new
        ]
        # Huset har det hele med. Ellers er det målerne lagt sammen
        more = sum(found[k][1] - found[k][2] for k in ([""] if "" in new else new))
        prices = list(self.prices.slots.values())
        if prices:
            cost = more * 8.76 * sum(prices) / len(prices)
            rows.append(self.say("grow_cost", cost=self.money(cost, 0)))
        rows.append(self.say("grow_look"))
        await self._push(self.say("grow"), "\n".join(rows), "wattmate-grow")

    # --- næsten gratis strøm ---------------------------------------------------------------

    @property
    def free_to(self) -> float:
        """Så lidt skal en kWh koste med det hele. En krone er mindre værd end en euro."""
        own = self.book.settings["free_to"]
        crowns = self.hass.config.currency in ("DKK", "SEK", "NOK", "ISK", "CZK")
        return own if own is not None else 0.1 if crowns else 0.01

    def free_times(self) -> list[dict[str, Any]]:
        """Tidsrum på mindst en halv time, hvor strømmen er næsten gratis, fra nu af."""
        rows: list[dict[str, Any]] = []
        if not self.book.settings["free"]:
            return rows
        for slot, price in self.prices.slots.items():
            if price > self.free_to or slot + QUARTER <= self.now:
                continue
            if rows and rows[-1]["end"] == slot:
                rows[-1].update(end=slot + QUARTER, low=min(rows[-1]["low"], price))
            else:
                rows.append({"start": slot, "end": slot + QUARTER, "low": price})
        return [
            {**{k: r[k].isoformat() for k in ("start", "end")}, "low": round(r["low"], 4)}
            for r in rows
            if r["end"] - r["start"] >= 2 * QUARTER
        ]

    async def _free(self, local: datetime) -> None:
        """Sig det én gang, så snart priserne er kendt, men ikke om natten."""
        if not self.book.settings["phones"] or not 7 <= local.hour < 22:
            return
        told = self.book.free
        new = [r for r in self.free_times() if not told or r["start"] >= told]
        if not new:
            return
        self.book.free = new[-1]["end"]
        await self.changed()
        lines = []
        for row in new[:4]:
            start, end = (
                datetime.fromisoformat(row[k]).astimezone(self.zone) for k in ("start", "end")
            )
            day = self.say("free_today" if start.date() == local.date() else "free_tomorrow")
            clock = f"{start:%H:%M}–{end:%H:%M}"
            lines.append(self.say("free_row", day=day, time=clock, low=self.money(row["low"])))
        names = [m["name"] for m in self.book.machines.values()][:4]
        if names:
            lines.append(self.say("free_use", names=", ".join(names)))
        title = self.say("free_below" if min(r["low"] for r in new) < 0 else "free")
        await self._push(title, "\n".join(lines), "wattmate-free")

    # --- husbatteriet ----------------------------------------------------------------------

    @callback
    def plan_battery(self) -> None:
        setup = self.book.settings["battery"]
        if not setup:
            self.battery = None
            return
        level, state = None, self.hass.states.get(setup["sensor"]) if setup["sensor"] else None
        try:
            level = float(state.state) if state else None
        except ValueError:
            level = None
        if level is None or not 0 <= level <= 100:
            level = None
        use = self._usual[1] if self._usual else {}
        # Uden en måler regnes der med det, huset altid bruger, og mindst en halv kWh i timen
        base = max(self.book.settings["base"] / 1000, 0.5)
        found = battery.plan(
            self.prices,
            self.now,
            setup,
            setup["keep"] if level is None else level,
            {h: use.get(h, base) for h in range(24)},
            self.zone,
        )
        # Uden priser er der ingen plan, og så skal der ikke stå, at den ikke kan betale sig
        self.battery = found and {
            **found,
            "level": level,
            "now": battery.doing(found, self.now),
        }

    async def _battery(self, local: datetime) -> None:
        """Ny plan hvert kvarter, og en hændelse, når batteriet skal noget andet."""
        if not self.book.settings["battery"]:
            self._doing = ""
            return
        if self._usual is None or self._usual[0] != local.date():
            try:
                self._usual = local.date(), await house_day(self.usage, self.house, local)
            except Exception:  # statistikken må ikke kunne vælte os
                _LOGGER.warning("Husets forbrug kunne ikke læses", exc_info=True)
                self._usual = local.date(), {}
        elif local.minute % 15 and (self.battery or not self.prices.slots):
            return
        self.plan_battery()
        self.tell()
        if self.battery and self.battery["now"] != self._doing and self.prices.slots:
            self._doing = self.battery["now"]
            data = {"do": self._doing, "level": self.battery["level"]}
            self.hass.bus.async_fire(EVENT_BATTERY, data)

    # --- elbilen ---------------------------------------------------------------------------

    @callback
    def plan_cars(self) -> None:
        for key in list(self.book.machines):
            self.book.charge(key, self.prices, self.now, self.zone)
        self.book.charges = {k: v for k, v in self.book.charges.items() if k in self.book.machines}

    def _in(self, machine: dict[str, Any]) -> bool | None:
        """Sidder stikket i bilen? None = der er ikke valgt noget, der ved det."""
        state = self.hass.states.get(machine["trigger"]) if machine["trigger"] else None
        if state is None or state.domain in ("button", "input_button"):
            return None
        return {"on": True, "off": False}.get(state.state)

    async def _cars(self, local: datetime) -> None:
        """Tænd og sluk laderne, som planen siger. Der bliver kun gjort noget, når planen skifter,
        så man altid selv kan tænde eller slukke imens."""
        now, gone = self.now, self.now - (self._ticked or self.now)
        self._ticked = now
        if gone <= timedelta(minutes=10):  # ellers har Home Assistant været væk
            for key in self.book.machines:
                self.book.charged(key, gone)
        self.plan_cars()
        save = False
        for key in list(self.book.machines):
            if (machine := self.book.machines.get(key)) is None or not machine["drive"]:
                continue
            found, state = self.book.charges.get(key), machine["drive"]
            if found is None:  # ladeplanen er slået fra, eller der er ikke flere ture
                if state["on"] and machine["smart"] and not await self._charger(key, False):
                    continue
                machine["drive"], save = None, True
                continue
            unplugged = self._in(machine) is False
            on = found["now"] and not unplugged and not self.book.paused
            if on != state["on"]:
                save |= await self._charger(key, on)
            if found["short"] > 0.5 and not state["told"] and not unplugged:
                state = machine["drive"] or state
                state["told"] = save = True
                await self._short(key, found)
        if self._plugged != local.date() and PLUG <= local.hour < PLUG + 2:
            self._plugged = local.date()
            await self._unplugged(local)
        if save:
            await self.changed()
        elif self.book.charges and local.minute % 5 == 0:
            self.tell()

    async def _charger(self, key: str, on: bool) -> bool:
        """Tænd eller sluk. Svarer med, om det lykkedes. Ellers prøves der igen om et minut."""
        machine = self.book.machine(key)
        entity = machine["starter"]
        state = self.hass.states.get(entity)
        try:
            if state is None or state.state == "unavailable":
                raise BookError("offline")
            action = "turn_on" if on else "turn_off"
            await self._call(entity.split(".")[0], action, {"entity_id": entity})
        except BookError:
            if on and key not in self._mute:
                self._mute.add(key)
                text = self.say("car_failed_text", name=machine["name"])
                await self._push(self.say("car_failed"), text, f"wattmate-{key}")
            return False
        self._mute.discard(key)
        if key not in self.book.machines:
            return False
        self.book.charging(key, on, self.prices, self.now, self.zone)
        return True

    async def _short(self, key: str, found: dict[str, Any]) -> None:
        """Bilen kan ikke nå det hele, før den skal køre."""
        machine, when = self.book.machine(key), self._when(found["until"])
        row = self.book.charge_view(key)
        if row and row["reach"] is not None:
            text = self.say("car_short_text", level=row["reach"], when=when)
        else:
            text = self.say("car_short_kwh", kwh=self.number(found["short"], 0), when=when)
        title = self.say("car_short", name=machine["name"])
        await self._push(title, text, f"wattmate-short-{key}")

    async def _unplugged(self, local: datetime) -> None:
        """Står bilen uden stik om aftenen, og skal den køre i morgen, så sig det."""
        if self.book.paused:
            return
        for key, found in list(self.book.charges.items()):
            machine = self.book.machines.get(key)
            soon = found["until"] - self.now < timedelta(hours=16)
            if machine is None or not soon or found["kwh"] < 1 or self._in(machine) is not False:
                continue
            title = self.say("car_plug", name=machine["name"])
            kwh = self.number(found["kwh"], 0)
            text = self.say("car_plug_text", when=self._when(found["until"]), kwh=kwh)
            await self._push(title, text, f"wattmate-plug-{key}")

    async def rush(self, key: str, on: bool) -> None:
        """Lad nu, uanset prisen, til bilen er fuld, eller følg planen igen."""
        machine = self.book.machine(key)
        if not machine["drive"] or key not in self.book.charges:
            raise BookError("nodrive")
        machine["drive"]["rush"] = on
        await self._cars_now()

    async def tour(self, key: str, data: dict[str, Any]) -> None:
        """Næste tur er anderledes end ugeplanen."""
        self.book.set_tour(key, data, self.now, self.zone)
        if state := self.book.machine(key)["drive"]:
            state["told"] = False
        await self._cars_now()

    async def _cars_now(self) -> None:
        """Vent ikke på det næste minut, når nogen lige har trykket."""
        await self._cars(self.now.astimezone(self.zone))
        await self.changed()

    # --- hvad koster det? ------------------------------------------------------------------

    async def costs(self, amounts: dict[str, Any]) -> dict[str, Any]:
        """Prisen nu og på den billigste tid det næste døgn, for alt på listen."""
        settings, now = self.book.settings, self.now
        flows = merge_flows(settings["flows"], await energy_flows(self.hass))
        water = heat = None
        for flow in flows:
            price = flow["known"] if flow["price"] is None else flow["price"]
            if price is None:
                continue
            if flow["kind"] == "water" and water is None:
                water = price + (flow["drain"] or 0)
            state = self.hass.states.get(flow["id"])
            unit = str(state.attributes.get("unit_of_measurement")) if state else ""
            if flow["kind"] == "heat" and heat is None and SHOWN.get(unit, ("",))[0] == "kWh":
                heat = price  # en m³ gas og en m³ fjernvarme giver ikke det samme
        heat = heat if settings["hot_price"] is None else settings["hot_price"]
        way = settings["hot"]
        if not way:
            kinds = {m["kind"] for m in self.book.machines.values()}
            way = "power" if "water" in kinds else "heat" if heat is not None else ""
        room = self.book.beside("", self.prices, now)
        until = now + timedelta(days=1)

        def row(ident: str, used: cost.Use, mine: Any = None) -> dict[str, Any]:
            shape = flat(used.hours, used.kwh + cost.warm(used.heat, way))
            if mine:
                shape = mine
            best = room.best(now, shape, self.zone, until=until)
            out = cost.total(used, room.cost(now, shape), way, water, heat)
            later = None
            if best and out["lines"].get("power") is not None:
                save = out["lines"]["power"] - best["cost"]
                if save >= 0.05:
                    later = {"start": best["start"].isoformat(),
                             "sum": round(out["sum"] - save, 4)}  # fmt: skip
            kwh = sum(shape) if used.kwh or used.heat else 0
            return {"id": ident, **out, "later": later, "kwh": round(kwh, 3),
                    "litres": round(used.litres, 1), "hours": round(used.hours, 2)}  # fmt: skip

        rows, own = [], set()
        for key, machine in self.book.machines.items():
            if machine["kind"] not in ("washer", "dryer", "dishwasher", "oven"):
                continue
            own.add(machine["kind"])
            usual = self.book.usual(key)
            litres = cost.OWN.get(machine["kind"], 0.0)
            used = cost.Use(usual["hours"], usual["kwh"], litres, 0.0)
            rows.append({**row(key, used, usual["shape"]), "name": machine["name"],
                         "kind": machine["kind"], "measured": bool(usual["measured"])})  # fmt: skip
        for key, thing in cost.THINGS.items():
            if key in own:
                continue
            amount = number(amounts.get(key), 0, thing.top)
            amount = thing.usual if not amount else amount
            rows.append({**row(key, cost.use(key, amount)), "unit": thing.unit, "amount": amount,
                         "top": thing.top, "usual": thing.usual})  # fmt: skip
        for thing in settings["things"]:
            rows.append({**row(thing["id"], cost.own(thing)), "name": thing["name"], "own": True})
        return {"rows": rows, "way": way, "water": water is not None, "heat": heat}

    async def _silent(self, local: datetime) -> None:
        """Sig det én gang, når priserne er blevet væk. Ellers venter maskinerne forgæves."""
        if not self.book.settings["price"] or self.prices.at(self.now) is not None:
            self._blank, self._told_blank = None, False
            return
        self._blank = self._blank or self.now
        since = (self.now - self._blank) / timedelta(minutes=1)
        # Kommer den sjette time om natten, venter beskeden til om morgenen
        if since >= SILENT * 60 and 7 <= local.hour < 21 and not self._told_blank:
            self._told_blank = True
            text = self.say("no_price_text", hours=int(since // 60))
            await self._push(self.say("no_price"), text, "wattmate-no-price")

    def _got(self, slots: Any, parts: Any, spread: float) -> None:
        self._raw.update(slots)
        self._parts.update(parts)
        today = self.now.astimezone(self.zone).date()
        rates = bid.rates(self._parts, today, self.zone)
        self.book.rates = bid.keep(self.book.rates, today, rates)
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
        new = Book(self.book.dump(), self.zone)
        new.set_settings({"deal": raw["deal"], "price": danish.SOURCE, "tomorrow": ""})
        if new.settings["deal"] is None:
            raise BookError("invalid")
        slots, parts = await self._deal_prices(new.settings["deal"])
        for name in ("deal", "price", "tomorrow"):  # andet kan være ændret imens
            self.book.settings[name] = new.settings[name]
        self.read_prices()
        self._got(slots, parts, random.random())
        self.gone, self._check = 0, self.now + timedelta(days=1)
        await self.changed()

    def sources(self) -> list[dict[str, str]]:
        """Alt i Home Assistant, der har en liste med priser."""
        found = []
        for state in self.hass.states.async_all(("sensor", "binary_sensor", "event")):
            unit = str(state.attributes.get("unit_of_measurement") or "")
            if (not unit or "/" in unit) and len(self._from(state.entity_id)) >= 8:
                found.append({"id": state.entity_id, "name": str(state.name)})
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
        wanted |= {m["battery"] for m in self.book.machines.values() if m["battery"]}
        self._loaded = {}  # det, der siger, at en maskine er fyldt -> maskinerne
        self._operating = {}  # det, der fortæller, hvad en maskine laver -> maskinerne
        for key, machine in self.book.machines.items():
            trigger = machine["trigger"]
            if machine["starter"].startswith(APPLIANCE):
                known = appliance.parts(self.hass, machine["starter"])
                wanted |= set(known.values())
                if "state" in known:
                    self._operating.setdefault(known["state"], []).append(key)
                trigger = known.get("remote", "")
            if machine["chooser"]:
                wanted.add(machine["chooser"])
            if machine["auto"] and trigger:
                wanted.add(trigger)
                self._loaded.setdefault(trigger, []).append(key)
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
        unit = str(state.attributes.get("unit_of_measurement"))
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
        for key, machine in list(self.book.machines.items()):
            if machine["battery"] == entity and key in self.book.machines:
                self.read_levels()
                await self._charged(key)
        save = self._measure(entity)
        if entity in self._operating:
            await self._operated(event)
            save = True
        if save:
            await self.changed()
        elif not any(m["meter"] == entity for m in self.book.machines.values()):
            self.tell()  # fx nedtælling eller fjernstart
        if entity in self._loaded and _turned_on(event):
            for key in list(self._loaded[entity]):
                await self._automatic(key)

    async def _automatic(self, key: str) -> None:
        """Maskinen er fyldt og klar: vælg selv det billigste tidspunkt."""
        machine = self.book.machines.get(key)
        if machine is None or machine["plan"] or self.book.paused or machine["smart"]:
            return
        now = self.control(machine)
        if now["state"] in appliance.BUSY:
            return
        program = machine["program"] or now["program"] or ""
        best = self.book.best(key, self.prices, self.now, self.zone, program)
        try:
            if best is None:
                raise BookError("no_time")
            await self.told(key, program, await self.begin(key, program, best["start"]))
        except BookError as err:
            await self._not_started(machine, key, str(err))

    async def _not_started(self, machine: dict[str, Any], key: str, why: str) -> None:
        text = self.say(f"e_{why}" if f"e_{why}" in SAY else "failed")
        await self._push(self.say("late", name=machine["name"]), text, f"wattmate-{key}")

    async def _operated(self, event: Event[EventStateChangedData]) -> None:
        """En maskine fra Home Connect laver noget nyt."""
        old, new = event.data["old_state"], event.data["new_state"]
        if new is None or new.state in appliance.GONE or (old and old.state == new.state):
            return
        before = None if old is None or old.state in appliance.GONE else old.state
        for key in list(self._operating.get(new.entity_id, [])):
            if (machine := self.book.machines.get(key)) is None:
                continue
            program = appliance.status(self.hass, machine["starter"])["program"] or ""
            if run := self.book.cycle(
                key, before, new.state, program, self.prices, self.now, self.zone
            ):
                await self._finished(key, run)

    # --- hvert minut -----------------------------------------------------------------------

    async def _minute(self, moment: datetime) -> None:
        local = self.now.astimezone(self.zone)  # før beskederne, for de kan tage tid at sende
        self._look_up()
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
        programs = {
            k: m["plan"].get("program", "") for k, m in self.book.machines.items() if m["plan"]
        }
        for key, auto, late in self.book.due(self.now):
            save = True
            await self._due(key, auto, late, programs[key])
        save |= len(programs) != sum(bool(m["plan"]) for m in self.book.machines.values())
        for key, machine in list(self.book.machines.items()):
            if key in self.book.machines and machine["daily"] and not self.runs(machine):
                told = machine["told"]
                if end := self.book.tip(key, self.prices, self.now, self.zone):
                    await self._tip(key, machine["name"], end)
                save |= told != machine["told"]
        if local.minute == 0 and local.hour == self.book.settings["morning"]:
            await self._morning(local)
        running = any(m["run"] for m in self.book.machines.values())
        if save or (running and local.minute % 5 == 0):
            await self.changed()
        elif running or local.minute % 15 == 0:
            self.tell()
        if local.minute % 10 == 0:
            await self.find_house()
        await self.fetch()  # spørger kun, når det er tid
        await self._silent(local)
        await self._water(local)
        await self._bill(local)
        await self._battery(local)
        await self._cars(local)
        if local.minute == 13:  # Home Assistant har gjort den sidste time op
            await self._left(local)
        if local.minute % 15 == 1:  # lige efter nye priser
            await self._free(local)
        await self._follow_water()

    async def _tip(self, key: str, name: str, end: datetime) -> None:
        clock = f"{end.astimezone(self.zone):%H:%M}"
        cost = self.prices.cost(self.now, self.book.usual(key)["shape"])
        if cost is None:
            text = self.say("tip_text", end=clock)
        else:
            text = self.say("tip_cost", end=clock, cost=self.money(cost))
        machine = self.book.machine(key)
        actions = [] if machine["meter"] or machine["starter"] else [
            {"action": STARTED + key, "title": self.say("started")}
        ]  # fmt: skip
        await self._push(self.say("tip", name=name), text, f"wattmate-{key}", actions, "now")

    async def _finished(self, key: str, run: dict[str, Any]) -> None:
        data = {k: run[k] for k in ("name", "start", "end", "kwh", "cost")}
        self.hass.bus.async_fire(EVENT_DONE, {"machine": key, **data})
        machine = self.book.machines.get(key)
        if machine is None or not machine["tell"]:
            return
        kwh = self.number(run["kwh"])
        if not run["measured"]:
            text = self.say("empty")
        elif run["cost"] is None:
            text = self.say("used", kwh=kwh)
        else:
            text = self.say("used_cost", kwh=kwh, cost=self.money(run["cost"]))
        await self._push(self.say("done", name=run["name"]), text, f"wattmate-{key}")

    async def _due(self, key: str, auto: bool, late: bool, program: str = "") -> None:
        """Planen er nået til. Start den, eller sig til."""
        if (machine := self.book.machines.get(key)) is None:
            return
        tag = f"wattmate-{key}"
        if late:
            title = self.say("late", name=machine["name"])
            await self._push(title, self.say("late_why"), tag)
            return
        cost = self.prices.cost(self.now, self.book.usual(key, program)["shape"])
        text = self.say("cheap") if cost is None else self.say("cost", cost=self.money(cost))
        own = machine["starter"].startswith(APPLIANCE)
        if auto:
            try:
                await self.begin(key, program)
                await self._push(self.say("auto", name=machine["name"]), text, tag)
                return
            except BookError as err:
                why = f"e_{err}"
                text = self.say(why if why in SAY else "failed")
        actions = [] if machine["meter"] or own else [
            {"action": STARTED + key, "title": self.say("started")}
        ]  # fmt: skip
        await self._push(self.say("start", name=machine["name"]), text, tag, actions, "now")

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
        except Exception as err:  # en andens integration må ikke stoppe os
            _LOGGER.warning("%s kunne ikke startes: %s", entity, err)
            return False
        return True

    # --- Home Connect ----------------------------------------------------------------------

    async def _home_connect(self, action: str, machine: dict[str, Any], **data: Any) -> None:
        device = machine["starter"].removeprefix(APPLIANCE)
        try:
            await self.hass.services.async_call(
                appliance.DOMAIN, action, {"device_id": device, **data}, blocking=True
            )
        except Exception as err:  # en andens integration må ikke stoppe os
            _LOGGER.warning("%s tog ikke imod %s: %s", machine["name"], action, err)
            raise BookError("machine") from err

    async def _call(self, domain: str, action: str, data: dict[str, Any]) -> None:
        try:
            await self.hass.services.async_call(domain, action, data, blocking=True)
        except Exception as err:  # en andens integration må ikke stoppe os
            _LOGGER.warning("%s kunne ikke bruges: %s", data["entity_id"], err)
            raise BookError("machine") from err

    def _startable(self, key: str) -> tuple[dict[str, Any], dict[str, Any]]:
        machine = self.book.machine(key)
        if not machine["starter"]:
            raise BookError("starter")
        return machine, self.control(machine)

    def offer(
        self, key: str, program: str, ready: int | None, at: datetime | None
    ) -> dict[str, Any]:
        """Hvad et program koster nu, og hvornår det er billigst."""
        usual = self.book.usual(key, program)
        best = self.book.best(key, self.prices, self.now, self.zone, program, ready)
        cost, prices = self.prices.cost(self.now, usual["shape"]), self.prices
        starts = self.book.starts(key, self.prices, self.now, self.zone, program, ready)
        length = timedelta(minutes=15 * len(usual["shape"]))
        # Hver halve time det næste døgn, så man selv kan vælge
        times = [
            {"start": s.isoformat(), "end": (s + length).isoformat(), "cost": c}
            for s, c in starts
            if s.minute % 30 == 0 and s < self.now + AHEAD
        ]
        return {
            "times": times,
            "co2": prices.grams(self.now, usual["shape"]),
            "parts": self._parts_of_day(times, best and best["start"]),
            "hours": usual["hours"],
            "kwh": usual["kwh"],
            "now": cost,
            "end": (self.now + timedelta(hours=usual["hours"])).isoformat(),
            "at": at
            and {
                "start": at.isoformat(),
                "end": (at + timedelta(hours=usual["hours"])).isoformat(),
                "cost": self.prices.cost(at, usual["shape"]),
            },
            "best": best
            and {
                "start": best["start"].isoformat(),
                "end": best["end"].isoformat(),
                "cost": best["cost"],
                "co2": prices.grams(best["start"], usual["shape"]),
            },
        }

    def compare(self, key: str) -> list[dict[str, Any]]:
        """Alle programmer side om side: tid, forbrug og pris nu og på det billigste tidspunkt."""
        rows = []
        for program in self.control(self.book.machine(key))["programs"]:
            usual = self.book.usual(key, program)
            best = self.book.best(key, self.prices, self.now, self.zone, program)
            rows.append(
                {
                    "program": program,
                    **{k: usual[k] for k in ("hours", "kwh", "measured")},
                    "now": self.prices.cost(self.now, usual["shape"]),
                    "best": best and best["cost"],
                }
            )
        return rows

    async def used(self) -> dict[str, Any]:
        """Brugt strøm for huset og enhederne."""
        now = self.now.astimezone(self.zone)
        settings = self.book.settings
        deal = settings["deal"] if settings["price"] == danish.SOURCE else None
        fees = settings["fees"] + (deal["monthly"] if deal else 0)
        return await overview(self.usage, settings, self.house, self.prices.slots, fees, now)

    async def compare_deals(self) -> dict[str, Any]:
        """Ens elaftale mod de andre, regnet med husets forbrug de seneste 30 dage."""
        deal = self.book.settings["deal"]
        if not deal or self.book.settings["price"] != danish.SOURCE:
            raise BookError("deal")
        grids = danish.suppliers(await self._get(f"{danish.API}/suppliers"))
        if not grids:
            raise BookError("net")
        area = next((g["area"] for g in grids if g["id"] == deal["supplier"]), None)
        if area is None:
            raise BookError("nogrid")
        house = (await self.used())["house"]
        kwh, guess = USUAL, True
        if house and house["from"]:
            days = (self.now - datetime.fromisoformat(house["from"])).total_seconds() / 86400
            if days >= 3 and (used := house["periods"]["month"]["kwh"]) > 0:
                kwh, guess = used * 30 / min(30, days), False
        firms = (await self.firms(area))["companies"]
        return {**danish.compare(firms, deal, kwh), "guess": guess}

    async def bid(self, raw: dict[str, Any]) -> dict[str, Any]:
        """Et tilbud på en elaftale, regnet med det, huset har brugt."""
        deal = self.book.settings["deal"]
        if not deal or self.book.settings["price"] != danish.SOURCE:
            raise BookError("deal")
        parts = list(self._parts.values())
        if not parts or not self.book.rates:
            raise BookError("net")
        hourly = raw.get("kind") != "fixed"
        price, monthly = number(raw.get("price"), -1 if hourly else 0, 20), raw.get("monthly")
        if price is None:
            raise BookError("number")
        if hourly and (deal["own"] is not None or bid.fixed(parts)):
            raise BookError("bid_fixed")  # så ved vi ikke, hvad timepriserne var
        now = self.now.astimezone(self.zone)
        extra = sum(p["supplier"] for p in parts) / len(parts) + deal["extra"]
        found = bid.compare(
            *await house_hours(self.usage, self.house, self.prices.slots, now),
            self.book.rates,
            {"extra": extra, "monthly": deal["monthly"]},
            {
                "fixed": None if hourly else price,
                "extra": price if hourly else 0,
                "monthly": number(monthly, 0, 5000) or 0,
            },
            now,
        )
        if found is None:
            raise BookError("bid_data")
        return found

    def _parts_of_day(
        self, times: list[dict[str, Any]], best: datetime | None
    ) -> list[dict[str, Any]]:
        """Den billigste start hver nat, morgen, formiddag, eftermiddag og aften.

        Tidsrummet med den allerbilligste er ikke med, for den står for sig selv."""

        def place(when: datetime) -> tuple[date, int]:
            local = when.astimezone(self.zone)
            return local.date(), bisect_right((6, 10, 12, 18), local.hour)

        found: dict[tuple[date, int], dict[str, Any]] = {}
        for row in times:
            key = place(datetime.fromisoformat(row["start"]))
            if key not in found or row["cost"] < found[key]["cost"] - 1e-9:
                found[key] = {**row, "part": key[1]}
        if best:
            found.pop(place(best), None)
        return list(found.values())

    async def begin(
        self, key: str, program: str = "", start: datetime | None = None
    ) -> dict[str, Any]:
        """Vælg program, og start nu eller senere. Maskinen venter helst selv.

        Samme rækkefølge som på maskinen: er den fri, er fjernstart slået til, er den tændt."""
        machine, now = self._startable(key)
        program = program or machine["program"]
        if program and now["programs"] and program not in now["programs"]:
            raise BookError("program")
        wait = appliance.seconds(start, self.now) if start else 0
        if start and now["delay"] and self.now + AHEAD + timedelta(hours=1) < start:
            raise BookError("far")
        if now["state"] is None:
            raise BookError("offline")
        if now["state"] in appliance.BUSY or key in self._starting:
            raise BookError("running")
        if now["remote"] is False:
            raise BookError("remote")
        if start and wait and not now["delay"]:
            self.book.plan(key, start, True, self.now, program)
            await self.changed()
            return {"state": "planned", "start": start.isoformat()}
        self._starting.add(key)
        try:
            if machine["starter"].startswith(APPLIANCE):
                await self._send(machine, program, wait)
                state = await self._answer(machine)
            else:
                state = await self._turn_on(key, machine, program)
        finally:
            self._starting.discard(key)
        if state is None:
            raise BookError("nostart")
        if state == "delayedstart" and start and key in self.book.machines:
            self.book.plan(key, start, True, self.now, program, own=True)
        await self.changed()
        return {"state": state, "start": start.isoformat() if start and wait else None}

    async def _send(self, machine: dict[str, Any], program: str, wait: int) -> None:
        power = appliance.parts(self.hass, machine["starter"]).get("power", "")
        if (state := self.hass.states.get(power)) and state.state == "off":
            await self._call("switch", "turn_on", {"entity_id": power})
            await asyncio.sleep(POWER_UP)
        if program:
            await self._home_connect(
                "set_program_and_options", machine, affects_to="selected_program", program=program
            )
        delay = {"b_s_h_common_option_start_in_relative": wait} if wait else {}
        await self._home_connect("start_selected_program", machine, **delay)

    async def _turn_on(self, key: str, machine: dict[str, Any], program: str) -> str:
        """Andre mærker: vælg programmet, hvis der er en liste, og tænd."""
        if program and (chooser := machine["chooser"]):
            data = {"entity_id": chooser, "option": program}
            await self._call(chooser.split(".")[0], "select_option", data)
        if not await self._start(machine["starter"]):
            raise BookError("machine")
        level = self.book.levels.get(key)
        machine["charging"] = level is not None and level < machine["target"]
        if not machine["meter"] and key in self.book.machines:
            self.book.started(key, self.prices, self.now, self.zone)
        return "run"

    async def _answer(self, machine: dict[str, Any]) -> str | None:
        """Vent på, at maskinen selv siger, at den er i gang eller venter."""
        for _ in range(ANSWER):
            state = appliance.status(self.hass, machine["starter"])["state"]
            if state in ("run", "delayedstart"):
                return state
            await asyncio.sleep(TICK)
        return None

    async def halt(self, key: str) -> None:
        """Stop programmet, eller glem en start, der venter."""
        machine, now = self._startable(key)
        if now["state"] in appliance.BUSY and machine["starter"].startswith(APPLIANCE):
            stop = appliance.parts(self.hass, machine["starter"]).get("stop")
            if not stop:
                raise BookError("machine")
            await self._call("button", "press", {"entity_id": stop})
        self.book.cancel(key)
        machine["charging"] = False
        await self.changed()

    async def silent(self, key: str, on: bool) -> None:
        machine, now = self._startable(key)
        if now["state"] != "run" or not now["silent"]:
            raise BookError("idle")
        await self._home_connect(
            "set_program_and_options",
            machine,
            affects_to="active_program",
            dishcare_dishwasher_option_silence_on_demand=on,
        )

    async def told(self, key: str, program: str, answer: dict[str, Any]) -> None:
        """Sig på telefonen, hvad der skete, når starten ikke kom fra skærmen."""
        machine = self.book.machine(key)
        program = program or machine["program"] or self._startable(key)[1]["program"] or ""
        shape = self.book.usual(key, program)["shape"]
        text = {"program": await appliance.program_name(self.hass, program)}
        if answer["start"] is None:
            title, message = self.say("auto", name=machine["name"]), self.say("began", **text)
        else:
            start = datetime.fromisoformat(answer["start"])
            cost = self.prices.cost(start, shape)
            text["start"] = f"{start.astimezone(self.zone):%H:%M}"
            title = self.say("waits", name=machine["name"])
            if cost is None:
                message = self.say("waits_text_free", **text)
            else:
                message = self.say("waits_text", **text, cost=self.money(cost))
        await self._push(title, message, f"wattmate-{key}")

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
        return await self._push("WattMate", "⚡ ✓", "wattmate-test", level="now")

    async def _bill(self, local: datetime) -> None:
        """Bliver måneden dyrere, end man vil have? Ses der efter én gang om dagen."""
        if self._billed == local.date() or not 9 <= local.hour < 21:
            return
        self._billed = local.date()
        settings = self.book.settings
        if not settings["budget"] and not any(f.get("budget") for f in settings["flows"]):
            self._billed = None  # sæt den i dag, og der bliver set efter i dag
            return
        try:
            used = await self.used()
        except Exception:  # statistikken må ikke kunne vælte os
            _LOGGER.warning("Regningen kunne ikke læses", exc_info=True)
            return
        # Alle tekster laves først, for noget kan blive rettet, mens der sendes
        rows = []
        if found := self.book.too_much(used["bill"]):
            limit = self.money(settings["budget"])
            text = self.say(f"bill_{found[0]}", cost=self.money(found[1]), limit=limit)
            rows.append((self.say("bill"), text, "wattmate-bill"))
        for flow in used["flows"]:
            if found := self.book.too_much(flow["bill"], flow["id"]):
                key = "flow_over" if found[0] == "over" else "bill_about"
                limit = self.money(flow["budget"])
                text = self.say(key, cost=self.money(found[1]), limit=limit)
                title = self.say("flow_bill", name=flow["name"])
                rows.append((title, text, f"wattmate-bill-{flow['id']}"))
        if rows:
            await self.changed()
        for row in rows:
            await self._push(*row)

    async def _push(
        self,
        title: str,
        message: str,
        tag: str,
        actions: list[dict[str, str]] | None = None,
        level: str = "normal",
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
                await post.send(
                    self.hass, phone, {"title": title, "message": message, "data": data}, level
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

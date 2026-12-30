"""WattMate: kør de store maskiner, når strømmen er billigst."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import voluptuous as vol
from aiohttp import web
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.components.http.const import KEY_HASS_USER
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.http import KEY_HASS
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration
from homeassistant.util import dt as dt_util

from . import house, hub, mates
from .book import Book, BookError, clock, flat
from .const import BACKUP, DOMAIN, PANEL_URL, SIGNAL, STATIC_URL
from .coordinator import WattMate, WattMateEntry
from .prices import moment

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
PLATFORMS = ["sensor"]
FRONTEND = Path(__file__).parent / "frontend"


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Det, der kun må registreres én gang: filer, kommandoer og handlinger."""
    version = (await async_get_integration(hass, DOMAIN)).version
    # Versionen står i stien, så browseren henter alle filer igen efter en opdatering
    url = f"{STATIC_URL}/{version}"
    await hass.http.async_register_static_paths([StaticPathConfig(url, str(FRONTEND), True)])
    hass.data[DOMAIN] = {"url": f"{url}/wattmate.js", "version": str(version)}
    for command in (ws_subscribe, ws_do):
        websocket_api.async_register_command(hass, command)
    hass.http.register_view(BackupView())
    _register_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: WattMateEntry) -> bool:
    mate = entry.runtime_data = WattMate(hass, entry, hass.data[DOMAIN]["version"])
    await mate.load()
    await hub.attach(hass, entry)
    url = hass.data[DOMAIN]["url"]
    await panel_custom.async_register_panel(
        hass,
        frontend_url_path=PANEL_URL,
        webcomponent_name="wattmate-panel",
        sidebar_title="WattMate",
        sidebar_icon="mdi:lightning-bolt",
        module_url=url,
        embed_iframe=False,
        require_admin=False,
    )
    entry.async_on_unload(lambda: frontend.async_remove_panel(hass, PANEL_URL))
    frontend.add_extra_js_url(hass, url)  # kortet til dashboards
    entry.async_on_unload(lambda: frontend.remove_extra_js_url(hass, url))
    hass.data[DOMAIN]["mate"] = mate
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    mate.join()
    mate.tell()  # skærme, der allerede er åbne, får alt nu
    return True


async def async_unload_entry(hass: HomeAssistant, entry: WattMateEntry) -> bool:
    """Maskinerne og historikken bliver liggende, så de er der igen ved en ny installation."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    hass.data[DOMAIN].pop("mate", None)
    return True


def _mate(hass: HomeAssistant) -> WattMate | None:
    return hass.data.get(DOMAIN, {}).get("mate")


# ---- skærmen ----


@websocket_api.websocket_command({vol.Required("type"): "wattmate/subscribe"})
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Send alt nu, og hver gang noget ændres."""

    @callback
    def send() -> None:
        if mate := _mate(hass):
            connection.send_message(websocket_api.event_message(msg["id"], mate.public()))

    mates.watch(connection, msg["id"], async_dispatcher_connect(hass, SIGNAL, send))
    connection.send_result(msg["id"])
    send()


type Action = Callable[[WattMate, dict[str, Any]], Awaitable[Any]]


def _when(value: Any) -> datetime:
    when = dt_util.parse_datetime(str(value))
    if when is None or not 2000 < when.year < 2100:
        raise BookError("time")
    return dt_util.as_utc(when)


def _next(mate: WattMate, value: Any) -> datetime | None:
    """ "07:30" er næste gang, klokken er det derhjemme."""
    if (minutes := clock(value)) is None:
        return None
    day = mate.now.astimezone(mate.zone).date()
    when = moment(day, minutes, mate.zone)
    return when if when > mate.now else moment(day + timedelta(days=1), minutes, mate.zone)


async def _machine(mate: WattMate, data: dict[str, Any]) -> Any:
    key = mate.book.save_machine(data["machine"])
    await mate.changed()
    return {"id": key}


async def _remove_machine(mate: WattMate, data: dict[str, Any]) -> None:
    mate.book.remove_machine(data["id"])
    await mate.changed()


async def _plan(mate: WattMate, data: dict[str, Any]) -> None:
    start = _next(mate, data.get("at")) or _when(data["start"])
    program = str(data.get("program") or "")[:120]
    mate.book.plan(data["id"], start, bool(data.get("auto")), mate.now, program)
    await mate.changed()


async def _offer(mate: WattMate, data: dict[str, Any]) -> Any:
    program, ready = str(data.get("program") or ""), clock(data.get("ready"))
    return mate.offer(data["id"], program, ready, _next(mate, data.get("at")))


async def _favourite(mate: WattMate, data: dict[str, Any]) -> None:
    mate.book.favourite(data["id"], str(data.get("program") or ""))
    await mate.changed()


async def _programs(mate: WattMate, data: dict[str, Any]) -> Any:
    return {"programs": mate.compare(data["id"])}


async def _usage(mate: WattMate, data: dict[str, Any]) -> Any:
    return await mate.used()


async def _live(mate: WattMate, data: dict[str, Any]) -> Any:
    return {"rows": house.live(mate.hass, mate.house, mate.book.settings["live"])}


async def _run(mate: WattMate, data: dict[str, Any]) -> Any:
    start = _next(mate, data.get("at")) or (_when(data["start"]) if data.get("start") else None)
    return await mate.begin(data["id"], str(data.get("program") or ""), start)


async def _stop(mate: WattMate, data: dict[str, Any]) -> None:
    await mate.halt(data["id"])


async def _costs(mate: WattMate, data: dict[str, Any]) -> Any:
    amounts = data.get("amounts")
    return await mate.costs(amounts if isinstance(amounts, dict) else {})


async def _tour(mate: WattMate, data: dict[str, Any]) -> None:
    await mate.tour(data["id"], data)


async def _rush(mate: WattMate, data: dict[str, Any]) -> None:
    await mate.rush(data["id"], bool(data["on"]))


async def _silent(mate: WattMate, data: dict[str, Any]) -> None:
    await mate.silent(data["id"], bool(data["on"]))


async def _cancel(mate: WattMate, data: dict[str, Any]) -> None:
    if (mate.book.machine(data["id"])["plan"] or {}).get("own"):
        await mate.halt(data["id"])  # planen ligger i maskinen
        return
    mate.book.cancel(data["id"])
    await mate.changed()


async def _started(mate: WattMate, data: dict[str, Any]) -> None:
    mate.book.started(data["id"], mate.prices, mate.now, mate.zone)
    await mate.changed()


async def _remove_run(mate: WattMate, data: dict[str, Any]) -> None:
    mate.book.remove_run(data["id"])
    await mate.changed()


async def _calm(mate: WattMate, data: dict[str, Any]) -> None:
    mate.book.calm(data["id"], mate.now)
    await mate.changed()


async def _settings(mate: WattMate, data: dict[str, Any]) -> None:
    mate.book.set_settings(data["settings"])
    await mate.changed()


async def _import(mate: WattMate, data: dict[str, Any]) -> None:
    if data["how"] not in ("add", "replace"):
        raise BookError("invalid")
    await mate.use_import(data["how"] == "replace")


async def _grids(mate: WattMate, data: dict[str, Any]) -> Any:
    return await mate.grids(data.get("address"))


async def _address(mate: WattMate, data: dict[str, Any]) -> Any:
    return await mate.search_address(str(data["text"]))


async def _water_price(mate: WattMate, data: dict[str, Any]) -> Any:
    return await mate.water_price(data.get("address"))


async def _firms(mate: WattMate, data: dict[str, Any]) -> Any:
    return await mate.firms(data["area"])


async def _compare(mate: WattMate, data: dict[str, Any]) -> Any:
    return await mate.compare_deals()


async def _bid(mate: WattMate, data: dict[str, Any]) -> Any:
    return await mate.bid(data["bid"])


async def _deal(mate: WattMate, data: dict[str, Any]) -> None:
    await mate.use_deal(data)


async def _sources(mate: WattMate, data: dict[str, Any]) -> Any:
    await mate.find_house()
    return {"sources": mate.sources(), "meters": house.meters(mate.hass)}


async def _test(mate: WattMate, data: dict[str, Any]) -> Any:
    return {"sent": await mate.test()}


ACTIONS: dict[str, Action] = {
    "machine": _machine,
    "remove_machine": _remove_machine,
    "plan": _plan,
    "cancel": _cancel,
    "offer": _offer,
    "run": _run,
    "favourite": _favourite,
    "programs": _programs,
    "usage": _usage,
    "live": _live,
    "costs": _costs,
    "tour": _tour,
    "rush": _rush,
    "stop": _stop,
    "silent": _silent,
    "started": _started,
    "remove_run": _remove_run,
    "calm": _calm,
    "settings": _settings,
    "import": _import,
    "grids": _grids,
    "address": _address,
    "water_price": _water_price,
    "firms": _firms,
    "compare": _compare,
    "bid": _bid,
    "deal": _deal,
    "sources": _sources,
    "test": _test,
}
ADMIN = (
    "machine",
    "remove_machine",
    "settings",
    "import",
    "grids",
    "address",
    "water_price",
    "firms",
    "compare",
    "bid",
    "deal",
)  # her vælges det, der kan tændes


@websocket_api.websocket_command(
    {
        vol.Required("type"): "wattmate/do",
        vol.Required("action"): vol.In(list(ACTIONS)),
        vol.Optional("data", default={}): dict,
    }
)
@websocket_api.async_response
async def ws_do(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    if (mate := _mate(hass)) is None:
        connection.send_error(msg["id"], "not_loaded", "WattMate is not set up")
        return
    if msg["action"] in ADMIN and not connection.user.is_admin:
        connection.send_error(msg["id"], "admin", "Only administrators can change this")
        return
    try:
        work = ACTIONS[msg["action"]](mate, msg["data"])
        if msg["action"].startswith("remove_"):
            result = await mate.regrets.run(work, whole=True)
        else:
            result = await work
    except BookError as err:
        connection.send_error(msg["id"], str(err), str(err))
    except (KeyError, TypeError, ValueError, AttributeError):
        connection.send_error(msg["id"], "invalid", "invalid")
    except HomeAssistantError as err:
        connection.send_error(msg["id"], "failed", str(err))
    else:
        connection.send_result(msg["id"], result)


# ---- backup ----

MAX_BACKUP = 10 * 1024 * 1024


class BackupView(HomeAssistantView):
    """Hent alt som en fil, eller se, hvad der er i en."""

    url = "/api/wattmate/backup"
    name = "api:wattmate:backup"

    async def get(self, request: web.Request) -> web.Response:
        if not request[KEY_HASS_USER].is_admin:
            raise Unauthorized
        if (mate := _mate(request.app[KEY_HASS])) is None:
            return self.json_message("not_loaded", 404)
        made = dt_util.now()
        head = {"app": "wattmate", "version": BACKUP, "made": made.isoformat()}
        text = json.dumps({**head, "data": mate.book.dump()}, ensure_ascii=False, indent=1)
        name = f"wattmate-{made:%Y-%m-%d}.json"
        return web.Response(
            text=text,
            content_type="application/json",
            headers={
                "Content-Disposition": f'attachment; filename="{name}"',
                "Cache-Control": "no-store",
            },
        )

    async def post(self, request: web.Request) -> web.Response:
        """Tag imod en backup, og svar med, hvad der er i den. Intet bliver ændret endnu."""
        if not request[KEY_HASS_USER].is_admin:
            raise Unauthorized
        if (mate := _mate(request.app[KEY_HASS])) is None:
            return self.json_message("not_loaded", 404)
        raw = bytearray()
        async for chunk in request.content.iter_chunked(65536):
            raw += chunk
            if len(raw) > MAX_BACKUP:
                return self.json_message("backup", 413)
        try:
            head = json.loads(raw)
            if head["app"] != "wattmate":
                raise BookError("backup")
            if int(head["version"]) > BACKUP:
                raise BookError("newer")
            made = datetime.fromisoformat(head["made"]).isoformat()
            book = Book.restore(head["data"], mate.zone)
        except BookError as err:
            return self.json_message(str(err), 400)
        except (KeyError, TypeError, ValueError, RecursionError):
            return self.json_message("backup", 400)
        mate.seen = book
        return self.json({"made": made, "machines": len(book.machines), "runs": len(book.runs)})


# ---- handlinger ----


def _find(book: Book, name: str) -> str:
    if name in book.machines:
        return name
    wanted = name.casefold().strip()
    found = [k for k, m in book.machines.items() if m["name"].casefold() == wanted]
    if len(found) != 1:
        key = "many" if found else "gone"
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key=key)
    return found[0]


def _minutes(value: Any) -> int | None:
    return None if value is None else value.hour * 60 + value.minute


def _register_services(hass: HomeAssistant) -> None:
    def mate() -> WattMate:
        if (found := _mate(hass)) is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="not_loaded")
        return found

    def best(call: ServiceCall) -> dict[str, Any]:
        """Den billigste start for en maskine, eller for et antal timer."""
        data, found = call.data, mate()
        book, now = found.book, found.now
        if "machine" in data:
            key = _find(book, data["machine"])
            program = data.get("program", "")
            ready = _minutes(data["ready"]) if "ready" in data else -1
            row = book.best(key, found.prices, now, found.zone, program, ready)
            shape = book.usual(key, program)["shape"]
        else:
            shape = flat(data["hours"], data["kwh"])
            ready = _minutes(data.get("ready"))
            row = found.prices.best(now, shape, found.zone, ready)
        if row is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_time")
        cost = found.prices.cost(now, shape)
        return {
            "start": dt_util.as_local(row["start"]).isoformat(),
            "end": dt_util.as_local(row["end"]).isoformat(),
            "cost": round(row["cost"], 2),
            "cost_now": None if cost is None else round(cost, 2),
        }

    async def get_best_time(call: ServiceCall) -> ServiceResponse:
        return best(call)

    async def run(key: str, program: str, start: datetime | None) -> None:
        """Start en maskine fra Home Connect, og sig på telefonen, hvad der skete."""
        try:
            answer = await mate().begin(key, program, start)
        except BookError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=str(err)
            ) from err
        await mate().told(key, program, answer)

    async def start(call: ServiceCall) -> None:
        await run(_find(mate().book, call.data["machine"]), call.data.get("program", ""), None)

    async def plan(call: ServiceCall) -> None:
        row, book = best(call), mate().book
        key = _find(book, call.data["machine"])
        auto = call.data["start_it"]
        program = call.data.get("program", "")
        if auto and book.machine(key)["starter"]:
            await run(key, program, _when(row["start"]))
            return
        try:
            book.plan(key, _when(row["start"]), auto, mate().now, program)
        except BookError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=str(err)
            ) from err
        await mate().changed()

    async def set_departure(call: ServiceCall) -> None:
        """Bilen skal køre på et andet tidspunkt end i ugeplanen, fx fra en kalender."""
        found = mate()
        key, at = _find(found.book, call.data["machine"]), call.data.get("at")
        row: dict[str, Any] = {"target": call.data.get("target")}
        if at is not None:
            local = at.astimezone(found.zone) if at.tzinfo else at
            row.update(day=local.date().isoformat(), at=f"{local:%H:%M}")
        elif "day" in call.data:  # bliver hjemme den dag
            row["day"] = call.data["day"].isoformat()
        try:
            await found.tour(key, row)
        except BookError as err:
            known = "time" if str(err) == "time" else "car"
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key=known) from err

    hass.services.async_register(
        DOMAIN,
        "set_departure",
        set_departure,
        vol.Schema(
            {
                vol.Required("machine"): cv.string,
                vol.Exclusive("at", "when"): cv.datetime,
                vol.Exclusive("day", "when"): cv.date,
                vol.Optional("target"): vol.All(vol.Coerce(float), vol.Range(10, 100)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "get_best_time",
        get_best_time,
        vol.Schema(
            {
                vol.Optional("machine"): cv.string,
                vol.Optional("hours", default=2): vol.All(vol.Coerce(float), vol.Range(0.25, 24)),
                vol.Optional("kwh", default=1): vol.All(vol.Coerce(float), vol.Range(0.01, 200)),
                vol.Optional("ready"): cv.time,
                vol.Optional("program"): cv.string,
            }
        ),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        "plan",
        plan,
        vol.Schema(
            {
                vol.Required("machine"): cv.string,
                vol.Optional("start_it", default=False): cv.boolean,
                vol.Optional("ready"): cv.time,
                vol.Optional("program"): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "start",
        start,
        vol.Schema({vol.Required("machine"): cv.string, vol.Optional("program"): cv.string}),
    )

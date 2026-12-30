"""En fejlrapport, man kan hente og dele. Filen er ens i seks af Mate-apps'ene.

MenuMate har sin egen, fordi den også fortæller om AI'en.
Den viser, hvordan appen er sat op, men intet, man selv har skrevet: navne, adresser og noter bliver
til "tekst", og enhederne vises uden deres navn. Så kan et nyt felt heller ikke slippe med."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import __version__ as HA_VERSION
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.loader import async_get_integration

from . import hub, mates

ENTITY = re.compile(r"^([a-z_]+)\.[a-z0-9_]+\Z")
FIELD = re.compile(r"^[a-z][a-z0-9_]{0,19}\Z")
CODE = re.compile(r"^[A-Za-z_]{1,24}\Z")
# Felter, der kun kan være et af appens egne ord
CODES = {
    "every", "kind", "language", "material", "outcome", "reason", "season", "state", "status",
    "unit", "why",
}  # fmt: skip
# Her er nøglen et id eller noget, man selv har skrevet
ROWS = {
    "bins", "cards", "cars", "cases", "cl", "codes", "contracts", "crafts", "drinks", "fed",
    "had", "jobs", "known", "lessons", "lists", "loose", "machines", "mails", "notes", "orders",
    "packed", "paints", "parcels", "parts", "past", "pets", "placed", "poured", "printers",
    "ratings", "replies", "rides", "spools", "swaps", "tasks", "things",
}  # fmt: skip
# Kun om det er udfyldt, for selv tallene kan sige noget om, hvem man er
HIDE = {
    "address", "addresses", "chip", "code", "gifts", "kids", "latitude", "longitude", "number",
    "people", "phone", "pills", "place", "plans", "plate", "serial", "sick", "sitter", "tag",
    "token", "vet",
}  # fmt: skip
DOMAINS = {
    "ai_task", "binary_sensor", "button", "calendar", "camera", "climate", "device_tracker",
    "input_boolean", "input_number", "light", "notify", "number", "person", "scene", "script",
    "select", "sensor", "switch", "todo", "vacuum", "weather", "zone",
}  # fmt: skip
MAX = 30  # rækker af hver slags


def _entity(hass: HomeAssistant, entity: str) -> str:
    """Enheden uden navn, og om den svarer."""
    domain, row = entity.split(".")[0], er.async_get(hass).async_get(entity)
    if (state := hass.states.get(entity)) is None:
        return f"{domain} (findes ikke)"
    value = state.state
    try:
        float(value)
    except ValueError:
        if value not in ("on", "off", "unavailable", "unknown"):
            value = "svarer"
    unit = state.attributes.get("unit_of_measurement")
    return f"{domain} ({', '.join(str(x) for x in (row and row.platform, value, unit) if x)})"


def _text(hass: HomeAssistant, value: str, field: str) -> str:
    if not value:
        return ""
    if (found := ENTITY.match(value)) and found[1] in DOMAINS:
        return _entity(hass, value)
    if field in CODES and CODE.match(value):
        return value
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return "tekst"
    return value if len(value) >= 10 and "-" in value else "tekst"


def plain(hass: HomeAssistant, value: Any, field: str = "") -> Any:
    if field in HIDE:
        return bool(value)
    if value is None or isinstance(value, bool | int | float):
        return value
    if isinstance(value, Mapping):
        if field not in ROWS:  # en række med appens egne felter
            return {
                str(k) if FIELD.match(str(k)) else f"#{i}": plain(hass, v, str(k))
                for i, (k, v) in enumerate(value.items(), 1)
            }
        out = {f"#{i}": plain(hass, v) for i, v in enumerate(list(value.values())[-MAX:], 1)}
        return {**out, "i alt": len(value)} if len(value) > MAX else out
    if isinstance(value, list | tuple | set):
        rows = [plain(hass, v, field if isinstance(v, str) else "") for v in list(value)[-MAX:]]
        return [f"{len(value)} i alt", *rows] if len(value) > MAX else rows
    return _text(hass, str(value), field)


def raw(mate: Any) -> Any:
    """Det, appen har gemt."""
    if (book := getattr(mate, "book", None)) is not None:
        return book.dump()
    if (bar := getattr(mate, "bar", None)) is not None:
        return bar.data
    # Tegningen af et hjem er privat, så der bliver kun talt
    floors = [h["plan"].get("floors") or [] for h in mate.homes.homes]
    return [
        {k: sum(len(f.get(k) or []) for f in rows) for k in ("rooms", "items")}
        | {"floors": len(rows)}
        for rows in floors
    ]


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    integration = await async_get_integration(hass, entry.domain)
    shared = hass.data[hub.KEY]
    return {
        "version": str(integration.version),
        "home_assistant": HA_VERSION,
        "options": {k: bool(v) for k, v in entry.options.items()},
        "apps": sorted(mates.apps(hass)),
        "trip": bool(shared.trip),
        "post": {
            **shared.brain.settings,
            "waiting": [len(rows) for rows in shared.brain.waiting.values()],
        },
        "data": plain(hass, raw(entry.runtime_data)),
    }

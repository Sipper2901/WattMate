"""Maskiner fra Home Connect (Bosch, Siemens, Neff, Gaggenau): program, forsinket start og stop.

Alt går gennem Home Assistants egen Home Connect. Er den der ikke, findes der ingen maskiner."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .book import APPLIANCE

DOMAIN = "home_connect"
# Enhedernes navne kan ændres, så de findes på slutningen af deres faste id
PARTS = {
    "-BSH.Common.Status.OperationState": "state",
    "-BSH.Common.Status.RemoteControlStartAllowed": "remote",
    "-BSH.Common.Setting.PowerState": "power",
    "-BSH.Common.Root.SelectedProgram": "program",
    "-BSH.Common.Option.StartInRelative": "wait",
    "-BSH.Common.Option.RemainingProgramTime": "finish",
    "-BSH.Common.Option.ProgramProgress": "progress",
    "-StopProgram": "stop",
    "-Dishcare.Dishwasher.Option.SilenceOnDemand": "silent",
    "-Dishcare.Dishwasher.Event.SaltLack": "salt",
    "-Dishcare.Dishwasher.Event.SaltNearlyEmpty": "salt_low",
    "-Dishcare.Dishwasher.Event.RinseAidLack": "rinse",
    "-Dishcare.Dishwasher.Event.RinseAidNearlyEmpty": "rinse_low",
}
# Kun maskiner, der er ment til at gå i gang alene. En ovn skal ikke startes af en elpris
KINDS = {
    "dishcare_dishwasher_": "dishwasher",
    "laundry_care_washer_": "washer",
    "laundry_care_dryer_": "dryer",
}
BUSY = ("run", "delayedstart", "pause", "aborting")
GONE = (None, "", "unknown", "unavailable")


@callback
def parts(hass: HomeAssistant, starter: str) -> dict[str, str]:
    """Maskinens enheder: {"state": "sensor.…", "remote": "binary_sensor.…"}"""
    device = starter.removeprefix(APPLIANCE)
    found = {}
    for row in er.async_entries_for_device(er.async_get(hass), device):
        if row.platform == DOMAIN:
            for end, name in PARTS.items():
                if row.unique_id.endswith(end):
                    found[name] = row.entity_id
    return found


def _programs(hass: HomeAssistant, known: dict[str, str]) -> list[str]:
    return _options(hass.states.get(known.get("program", "")))


def _options(state: State | None) -> list[str]:
    options = state.attributes.get("options") if state else None
    return [str(x) for x in options] if isinstance(options, list | tuple) else []


@callback
def found(hass: HomeAssistant) -> list[dict[str, str]]:
    """Alle opvaskemaskiner, vaskemaskiner og tørretumblere i Home Connect."""
    devices, rows = dr.async_get(hass), []
    ids = {
        e.device_id
        for e in er.async_get(hass).entities.values()
        if e.platform == DOMAIN and e.device_id
    }
    for key in ids:
        programs = _programs(hass, parts(hass, key))
        kind = next((k for p, k in KINDS.items() if programs and programs[0].startswith(p)), None)
        if kind and (device := devices.async_get(key)):
            name = device.name_by_user or device.name or "Home Connect"
            rows.append({"id": f"{APPLIANCE}{key}", "name": name, "kind": kind})
    return sorted(rows, key=lambda r: r["name"].casefold())


@callback
def status(hass: HomeAssistant, starter: str) -> dict[str, Any]:
    """Hvad maskinen laver lige nu, som skærmen og starten bruger det."""
    known = parts(hass, starter)

    def value(name: str) -> str | None:
        state = hass.states.get(known.get(name, ""))
        return None if state is None or state.state in GONE else state.state

    now = value("state")
    out: dict[str, Any] = {
        **model(hass, starter),
        "state": now,
        "remote": None if value("remote") is None else value("remote") == "on",
        "program": value("program"),
        "programs": _programs(hass, known),
        "names": known.get("program"),  # herfra kan skærmen få programmernes navne
        "delay": "wait" in known,
        "starts": None,
        "finish": None,
        "progress": None,
        "stop": "stop" in known,
        "silent": "silent" in known,
        "low": [k for k in ("salt", "rinse") if "present" in (value(k), value(f"{k}_low"))],
    }
    if now == "delayedstart" and (state := hass.states.get(known.get("wait", ""))):
        try:
            left = timedelta(seconds=float(state.state) + 30)
        except (ValueError, OverflowError):
            left = None
        if left is not None:  # maskinen tæller ned i hele minutter
            start = (state.last_updated + left).replace(second=0, microsecond=0)
            out["starts"] = start.isoformat()
    if now in ("run", "pause"):
        finish = dt_util.parse_datetime(value("finish") or "")
        out["finish"] = finish.isoformat() if finish else None
        try:
            out["progress"] = round(float(value("progress") or ""))
        except ValueError:
            pass
    return out


@callback
def model(hass: HomeAssistant, starter: str) -> dict[str, str]:
    """Mærke og modelnummer, som maskinen selv melder dem."""
    registry = dr.async_get(hass)
    device = registry.async_get(starter.removeprefix(APPLIANCE))
    if parent := getattr(device, "parent_device_id", None):
        device = registry.async_get(parent)  # en del af en maskine har ikke selv et mærke
    return {
        "maker": (device and device.manufacturer) or "",
        "model": (device and device.model) or "",
    }


@callback
def plain(hass: HomeAssistant, machine: dict[str, Any]) -> dict[str, Any]:
    """Det samme for andre mærker, hvor Home Assistant selv tænder på det rigtige tidspunkt."""
    starter = hass.states.get(machine["starter"])
    chooser = hass.states.get(machine["chooser"])
    ready = starter is not None and starter.state != "unavailable"
    # En stikkontakt er ikke maskinen, men en liste med programmer hører til den selv
    row = er.async_get(hass).async_get(machine["chooser"]) if machine["chooser"] else None
    return {
        **model(hass, (row and row.device_id) or ""),
        "state": "run" if machine["run"] else "ready" if ready else None,
        "remote": None,
        "program": None if chooser is None or chooser.state in GONE else chooser.state,
        "programs": _options(chooser),
        "names": machine["chooser"] or None,
        "delay": False,
        "starts": None, "finish": None, "progress": None,
        "stop": False, "silent": False, "low": [],
    }  # fmt: skip


async def program_name(hass: HomeAssistant, program: str) -> str:
    """Programmets navn på hjemmets sprog, fra Home Connects egne tekster."""
    if "_program_" not in program:
        return program
    texts = await async_get_translations(hass, hass.config.language, "entity", {DOMAIN})
    name = texts.get(f"component.{DOMAIN}.entity.select.selected_program.state.{program}")
    return name or program.split("_program_")[-1].replace("_", " ").capitalize()


def seconds(start: datetime, now: datetime) -> int:
    """Ventetiden i hele minutter, som maskinen vil have den."""
    return max(0, round((start - now).total_seconds() / 60) * 60)

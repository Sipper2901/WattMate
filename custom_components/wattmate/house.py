"""Hele husets forbrug lige nu: hvilken måler fortæller det?"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from homeassistant.core import HomeAssistant, State, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

UNITS = {"W": 1, "kW": 1000, "MW": 1_000_000}
# Navne, der plejer at være hele huset. De står i den rækkefølge, vi tror mest på
LIKELY = (
    r"watts_live|eloverblik|kamstrup|p1_meter|elmaaler|elmåler|electricity_meter|smart_meter",
    r"hele_huset|whole_house|house_power|home_power|husets|house_consumption|home_consumption",
    r"nuvaerende_elforbrug|current_consumption|power_consumption$|grid_power|mains",
)


def watts(state: State | None) -> float | None:
    """Målerens tal i watt. None = den svarer ikke."""
    if state is None:
        return None
    factor = UNITS.get(str(state.attributes.get("unit_of_measurement")))
    try:
        return None if factor is None else float(state.state) * factor
    except ValueError:
        return None


@callback
def meters(hass: HomeAssistant) -> list[dict[str, str]]:
    """Alle målere af watt, til listen i indstillingerne."""
    rows = [
        {"id": s.entity_id, "name": str(s.name)}
        for s in hass.states.async_all("sensor")
        if str(s.attributes.get("unit_of_measurement")) in UNITS
        and s.attributes.get("device_class", "power") == "power"
    ]
    return sorted(rows, key=lambda r: r["name"].casefold())


@callback
def guess(hass: HomeAssistant) -> str:
    """Den, der ligner hele huset mest. Den bliver kun foreslået, aldrig brugt uden et ja."""
    found = [row["id"] for row in meters(hass) if watts(hass.states.get(row["id"])) is not None]
    for pattern in LIKELY:
        if hits := [e for e in found if re.search(pattern, e)]:
            return min(hits, key=len)
    return ""


async def forecast(hass: HomeAssistant) -> dict[str, float]:
    """Ventet strøm fra solcellerne: {tidspunkt: Wh}, som i Home Assistants energi-overblik."""
    if "energy" not in hass.config.components:
        return {}
    from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415
    from homeassistant.components.energy.websocket_api import (  # noqa: PLC0415
        async_get_energy_platforms,
    )

    data: Any = (await async_get_manager(hass)).data or {}
    chosen = {
        entry_id
        for source in data.get("energy_sources", [])
        if source.get("type") == "solar"
        for entry_id in source.get("config_entry_solar_forecast") or []
    }
    out: dict[str, float] = {}
    if not chosen:
        return out
    platforms = await async_get_energy_platforms(hass)
    for entry_id in chosen:
        entry = hass.config_entries.async_get_entry(entry_id)
        if entry is None or entry.domain not in platforms:
            continue
        found: Any = await platforms[entry.domain](hass, entry_id) or {}
        for when, energy in (found.get("wh_hours") or {}).items():
            out[when] = out.get(when, 0) + float(energy)
    return out


async def from_energy(hass: HomeAssistant) -> str:
    """Måleren fra Home Assistants eget energi-overblik, hvis den er valgt der."""
    if "energy" not in hass.config.components:
        return ""
    from homeassistant.components.energy.data import async_get_manager  # noqa: PLC0415

    data: Any = (await async_get_manager(hass)).data or {}
    for source in data.get("energy_sources", []):
        if source.get("type") != "grid":
            continue
        for row in (source, *(source.get("power") or [])):
            entity = str(row.get("stat_rate") or "")
            if entity.startswith("sensor.") and hass.states.get(entity):
                return entity
    return ""


# Laver strøm, gemmer strøm eller regner sig frem. Det er ikke noget, en enhed bruger lige nu
NOT_USED = re.compile(
    r"solar|solcelle|\bpv\b|_pv_|inverter|batter|export|eksport|return|retur|feed_?in|produc|"
    r"produk|forecast|prognose|limit|graense|\bmax\b|_max(_|$)|_min(_|$)|peak|average|gennemsnit|"
    r"apparent|reactive|setpoint|capacity|available"
)
PHASE = re.compile(r"phase|fase|(^|_)l[123](_|$)")
WHOLE = re.compile("|".join(LIKELY[:2]))


@callback
def live(hass: HomeAssistant, main: str, chosen: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Enheder, der måler, hvor meget strøm de bruger lige nu. chosen er dem, man selv har slået
    til eller fra. Resten vises, hvis de ligner en enheds eget forbrug."""
    entities, devices, areas = er.async_get(hass), dr.async_get(hass), ar.async_get(hass)
    own, rows, whole = {m["id"]: m["show"] for m in chosen}, [], set()
    for meter in meters(hass):
        key = meter["id"]
        entry = entities.async_get(key)
        if key == main or (entry and entry.hidden_by):
            continue
        device = devices.async_get(entry.device_id) if entry and entry.device_id else None
        area = areas.async_get_area((entry and entry.area_id) or (device and device.area_id) or "")
        words = f"{key.split('.')[1]} {meter['name'].casefold()}"
        phase = bool(PHASE.search(words))
        if device and not phase:
            whole.add(device.id)
        name = (device.name_by_user or device.name) if device else None
        rows.append(
            {
                "id": key,
                "name": name or meter["name"],
                "meter": meter["name"],
                "room": area.name if area else "",
                "device": device.id if device else None,
                "phase": phase,
                "show": not NOT_USED.search(words) and not WHOLE.search(words),
            }
        )
    for row in rows:
        # Måler enheden både det hele og hver fase, ville faserne blive talt med to gange
        phase, device = row.pop("phase"), row.pop("device")
        row["show"] = own.get(row["id"], row["show"] and not (phase and device in whole))
    count = Counter(r["name"] for r in rows if r["show"])
    for row in rows:
        if count[row["name"]] > 1 or not row["show"]:
            row["name"] = row["meter"]  # en stikdåse med flere udtag
        del row["meter"]
    return sorted(rows, key=lambda r: r["name"].casefold())

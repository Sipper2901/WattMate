"""Maskiner, WattMate selv kan starte: Home Connect og andre mærker."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
from test_integration import ask, entry, prices  # noqa: F401

from custom_components.wattmate import appliance, coordinator
from custom_components.wattmate.book import Book, BookError
from custom_components.wattmate.const import DOMAIN

DISH = "dishcare_dishwasher_program_"
INTENSIV, ECO = f"{DISH}intensiv_70", f"{DISH}eco_50"
ENDS = {
    "state": ("sensor", "BSH.Common.Status.OperationState"),
    "remote": ("binary_sensor", "BSH.Common.Status.RemoteControlStartAllowed"),
    "power": ("switch", "BSH.Common.Setting.PowerState"),
    "program": ("select", "BSH.Common.Root.SelectedProgram"),
    "wait": ("number", "BSH.Common.Option.StartInRelative"),
    "finish": ("sensor", "BSH.Common.Option.RemainingProgramTime"),
    "progress": ("sensor", "BSH.Common.Option.ProgramProgress"),
    "stop": ("button", "StopProgram"),
    "silent": ("switch", "Dishcare.Dishwasher.Option.SilenceOnDemand"),
    "salt": ("sensor", "Dishcare.Dishwasher.Event.SaltNearlyEmpty"),
}


@pytest.fixture(autouse=True)
def _fast():
    with patch.object(coordinator, "POWER_UP", 0), patch.object(coordinator, "TICK", 0):
        yield


class Dishwasher:
    """En opvaskemaskine, der svarer som den rigtige."""

    def __init__(self, hass) -> None:
        self.hass, self.calls, self.obeys, self.fails = hass, [], True, False
        config = MockConfigEntry(domain="home_connect")
        config.add_to_hass(hass)
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=config.entry_id,
            identifiers={("home_connect", "123")},
            name="Opvaskemaskine",
        )
        self.starter, self.ids = f"home_connect:{device.id}", {}
        for name, (domain, end) in ENDS.items():
            row = er.async_get(hass).async_get_or_create(
                domain, "home_connect", f"123-{end}", device_id=device.id, config_entry=config
            )
            self.ids[name] = row.entity_id
        for name, value in (("state", "ready"), ("remote", "on"), ("power", "on")):
            self.set(name, value)
        self.set("program", ECO, options=[INTENSIV, ECO])
        self.set("salt", "off")
        for action in ("set_program_and_options", "start_selected_program"):
            hass.services.async_register("home_connect", action, self._call)
        hass.services.async_register("button", "press", self._stop)

    def set(self, name, value, **more) -> None:
        self.hass.states.async_set(self.ids[name], value, more)

    async def _call(self, call) -> None:
        self.calls.append((call.service, dict(call.data)))
        if self.fails:
            raise HomeAssistantError("nej")
        if call.data.get("affects_to") == "selected_program":
            self.set("program", call.data["program"], options=[INTENSIV, ECO])
        if call.service == "start_selected_program" and self.obeys:
            wait = call.data.get("b_s_h_common_option_start_in_relative")
            if wait:
                self.set("wait", str(wait))
            self.set("state", "delayedstart" if wait else "run")

    async def _stop(self, call) -> None:
        self.calls.append(("stop", dict(call.data)))
        self.set("state", "inactive")


async def add(hass, mate, client, **more):
    prices(hass)
    settings = {"price": "sensor.elpris", "phones": ["mobile_app_a"]}
    assert (await ask(client, "settings", {"settings": settings}))["success"]
    raw = {"name": "Opvask", "kind": "dishwasher", "program": INTENSIV, "tell": True, **more}
    return (await ask(client, "machine", {"machine": raw}))["result"]["id"]


@pytest.fixture
async def dish(hass, entry):  # noqa: F811
    return Dishwasher(hass)


async def test_den_bliver_fundet(hass, entry, dish, hass_ws_client) -> None:  # noqa: F811
    mate = entry.runtime_data
    (found,) = mate.public()["found"]
    assert found["name"] == "Opvaskemaskine" and found["kind"] == "dishwasher"
    assert found["control"]["programs"] == [INTENSIV, ECO]
    await add(hass, mate, await hass_ws_client(hass), starter=dish.starter)
    data = mate.public()
    assert data["found"] == [] and data["machines"][0]["control"]["remote"] is True
    assert data["machines"][0]["usual"]["hours"] == 2.25


async def test_billigst_venter_i_maskinen(hass, entry, dish, hass_ws_client, freezer) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    key = await add(hass, mate, client, starter=dish.starter)
    offer = (await ask(client, "offer", {"id": key, "program": INTENSIV, "at": "18:00"}))["result"]
    assert offer["best"]["start"] == "2026-12-28T12:45:00+00:00" and offer["now"] > 1
    assert offer["at"]["start"] == "2026-12-28T17:00:00+00:00"
    times = offer["times"]
    assert len(times) == 20 and all(x["start"][14:16] in ("00", "30") for x in times)
    assert min(x["cost"] for x in times) >= offer["best"]["cost"] - 1e-9
    assert offer["at"]["cost"] in [x["cost"] for x in times if x["start"] == offer["at"]["start"]]
    soon = (await ask(client, "offer", {"id": key, "ready": "15:00"}))["result"]["times"]
    assert soon and max(x["end"] for x in soon) <= "2026-12-28T14:00:00+00:00"
    late = (await ask(client, "offer", {"id": key, "ready": "15:00"}))["result"]["best"]
    assert late["end"] == "2026-12-28T14:00:00+00:00"
    freezer.tick(20)
    start = {"id": key, "program": INTENSIV, "start": offer["best"]["start"]}
    answer = (await ask(client, "run", start))["result"]
    await hass.async_block_till_done()
    assert answer["state"] == "delayedstart"
    device = dish.starter.split(":")[1]
    assert dish.calls == [
        ("set_program_and_options",
         {"device_id": device, "affects_to": "selected_program", "program": INTENSIV}),
        ("start_selected_program",
         {"device_id": device, "b_s_h_common_option_start_in_relative": 105 * 60}),
    ]  # fmt: skip
    row = mate.public()["machines"][0]
    assert row["plan"]["own"] and row["control"]["starts"] == "2026-12-28T12:45:00+00:00"
    assert (await ask(client, "run", {"id": key}))["error"]["code"] == "running"

    # Den går selv i gang, og Home Assistant starter den ikke en gang til
    freezer.move_to("2026-12-28T12:45:00+00:00")
    await mate._minute(mate.now)
    assert len(dish.calls) == 2 and mate.book.machines[key]["plan"]
    dish.set("state", "run")
    await hass.async_block_till_done()
    assert mate.book.machines[key]["plan"] is None
    assert any(r["level"] == "running" for r in mate.for_today())
    freezer.tick(timedelta(hours=2))
    dish.set("state", "finished")
    await hass.async_block_till_done()
    (run,) = mate.book.runs
    assert run["program"] == INTENSIV and run["timed"] and not run["measured"]
    assert mate.book.usual(key)["hours"] == 2 and mate.book.usual(key, ECO)["hours"] == 3.75
    assert sent[-1].data["title"] == "Opvask is done"
    assert Book.restore(mate.book.dump()).runs[0]["program"] == INTENSIV


async def test_det_der_kan_gaa_galt(hass, entry, dish, hass_ws_client) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    key = await add(hass, mate, client, starter=dish.starter)

    async def code(**more):
        answer = await ask(client, "run", {"id": key, **more})
        return answer.get("error", {}).get("code")

    dish.set("remote", "off")
    assert await code() == "remote"
    dish.set("remote", "on")
    assert await code(program="findes_ikke") == "program"
    far = (dt_util.utcnow() + timedelta(days=2)).isoformat()
    assert await code(start=far) == "far"
    dish.set("state", "unavailable")
    assert await code() == "offline"
    dish.set("state", "ready")
    assert not dish.calls
    dish.fails = True
    assert await code() == "machine"
    dish.fails, dish.obeys = False, False
    assert await code() == "nostart"
    assert mate.book.machines[key]["plan"] is None and not mate._starting
    dish.obeys = True
    turned = async_mock_service(hass, "switch", "turn_on")
    dish.set("power", "off")
    assert await code() is None and len(turned) == 1


async def test_stop_og_stille(hass, entry, dish, hass_ws_client) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    key = await add(hass, mate, client, starter=dish.starter)
    assert (await ask(client, "silent", {"id": key, "on": True}))["error"]["code"] == "idle"
    await ask(client, "run", {"id": key, "at": "18:00"})
    assert mate.book.machines[key]["plan"]["own"]
    assert (await ask(client, "cancel", {"id": key}))["success"]
    await hass.async_block_till_done()
    assert dish.calls[-1][0] == "stop" and mate.book.machines[key]["plan"] is None
    await ask(client, "run", {"id": key})
    assert (await ask(client, "silent", {"id": key, "on": True}))["success"]
    assert dish.calls[-1][1]["dishcare_dishwasher_option_silence_on_demand"] is True
    assert (await ask(client, "stop", {"id": key}))["success"]
    await hass.async_block_till_done()
    assert mate.book.runs == [] and mate.book.machines[key]["cycle"] is None


async def test_automatik_fra_fjernstart(hass, entry, dish, hass_ws_client) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    dish.set("remote", "off")
    key = await add(hass, mate, client, starter=dish.starter, auto=True)
    dish.set("remote", "unavailable")
    dish.set("remote", "on")  # tilbage efter en genstart er ikke et tryk
    await hass.async_block_till_done()
    assert not dish.calls
    dish.set("remote", "off")
    dish.set("remote", "on")
    await hass.async_block_till_done()
    assert mate.book.machines[key]["plan"]["own"]
    assert "Intensiv 70" in sent[-1].data["message"] or "Intensive" in sent[-1].data["message"]


async def test_handlinger(hass, entry, dish, hass_ws_client) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    await add(hass, mate, client, starter=dish.starter)
    data = {"machine": "opvask", "start_it": True, "program": ECO, "ready": "20:00"}
    await hass.services.async_call(DOMAIN, "plan", data, blocking=True)
    assert dish.calls[0][1]["program"] == ECO
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "start", {"machine": "opvask"}, blocking=True)


async def test_andet_maerke(hass, entry, hass_ws_client, freezer) -> None:  # noqa: F811
    """Liste med programmer, en knap, der starter, og en, der siger, at den er fyldt."""
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    hass.states.async_set("button.start", "unknown")
    hass.states.async_set("select.program", "Eco", {"options": ["Eco", "Hurtig"]})
    hass.states.async_set("input_button.fyldt", "unknown")
    chosen = async_mock_service(hass, "select", "select_option")
    pressed = async_mock_service(hass, "button", "press")
    key = await add(
        hass, mate, client, starter="button.start", chooser="select.program", program="Hurtig",
        trigger="input_button.fyldt", auto=True, hours=2, kwh=1,
    )  # fmt: skip
    hass.states.async_set("input_button.fyldt", "2026-12-28T11:00:01+00:00")
    await hass.async_block_till_done()
    plan = mate.book.machines[key]["plan"]
    assert plan["start"] == "2026-12-28T13:00:00+00:00" and "own" not in plan and not pressed
    freezer.move_to("2026-12-28T13:00:00+00:00")
    await mate._minute(mate.now)
    assert chosen[0].data["option"] == "Hurtig" and len(pressed) == 1
    assert len(mate.book.runs) == 1


async def test_daglig_besked(hass, entry, hass_ws_client, freezer) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    await add(hass, mate, client, kind="washer", program="", daily=True, hours=2, kwh=1)
    for clock in ("11:00", "12:59", "13:00", "13:01", "14:00"):
        freezer.move_to(f"2026-12-28T{clock}:00+00:00")
        await mate._minute(mate.now)
    assert len(sent) == 1 and sent[0].data["title"] == "Start Opvask now"


def test_forkert_opsaetning() -> None:
    book = Book()
    with pytest.raises(BookError):
        book.save_machine({"name": "A", "starter": "home_connect:"})
    with pytest.raises(BookError):
        book.save_machine({"name": "A", "starter": "switch.a", "chooser": "light.b"})
    key = book.save_machine({"name": "A", "starter": "switch.a", "auto": True, "chooser": ""})
    assert book.machines[key]["auto"] is False


async def test_knapper_med_tid_og_pris(hass, entry, dish, hass_ws_client) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    key = await add(hass, mate, client, starter=dish.starter, program="")
    row = mate.public()["machines"][0]
    # Uden et fast program er det maskinens eget, der gælder: Eco på 3 t 45 min
    offer = (await ask(client, "offer", {"id": key, "program": ECO}))["result"]
    assert row["quick"] == {k: offer[k] for k in row["quick"]} and offer["hours"] == 3.75
    best, parts = row["quick"]["best"], row["quick"]["parts"]
    assert parts and best["start"] not in [x["start"] for x in parts]
    assert all(x["cost"] >= best["cost"] for x in parts)
    assert len({x["part"] for x in parts}) == len(parts)
    ran = await ask(client, "run", {"id": key, "program": ECO, "start": parts[0]["start"]})
    assert ran["result"] == {"state": "delayedstart", "start": parts[0]["start"]}


async def test_farver_og_graenser(hass, entry, hass_ws_client) -> None:  # noqa: F811
    mate, client = entry.runtime_data, await hass_ws_client(hass)
    prices(hass)
    colors = ["#00aa00", "#FFCC00", "#cc0000"]
    new = {"price": "sensor.elpris", "cheap_to": "2,5", "dear_from": "3", "colors": colors}
    assert (await ask(client, "settings", {"settings": new}))["success"]
    data = mate.public()
    assert data["level"] == "cheap" and data["settings"]["colors"][1] == "#ffcc00"
    assert Book.restore(mate.book.dump()).settings["cheap_to"] == 2.5
    for bad, why in (({"cheap_to": 3}, "limits"), ({"colors": ["red"] * 3}, "invalid")):
        assert (await ask(client, "settings", {"settings": bad}))["error"]["code"] == why
    reset = {"cheap_to": "", "dear_from": "", "colors": []}
    assert (await ask(client, "settings", {"settings": reset}))["success"]
    assert mate.public()["level"] == "normal"


async def test_maerket_paa_en_del_af_en_maskine(hass) -> None:
    config = MockConfigEntry(domain="home_connect")
    config.add_to_hass(hass)
    registry = dr.async_get(hass)
    whole = registry.async_get_or_create(
        config_entry_id=config.entry_id, identifiers={("home_connect", "1")},
        manufacturer="Bosch", model="SMV6",
    )  # fmt: skip

    class Part:  # som en underenhed i Home Assistant: den har ikke selv et mærke
        parent_device_id = whole.id

    real = registry.async_get
    with patch.object(registry, "async_get", lambda i: Part() if i == "del" else real(i)):
        assert appliance.model(hass, "del") == {"maker": "Bosch", "model": "SMV6"}

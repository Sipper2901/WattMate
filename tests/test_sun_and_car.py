"""Egen sol, elbilen, loft over forbruget, rejse, gæster, sparet, kom i gang og stemmen."""

from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import async_mock_service
from test_integration import entry, prices  # noqa: F401

from custom_components.wattmate import house
from custom_components.wattmate.book import Book, flat
from custom_components.wattmate.prices import QUARTER, Prices

NOW = datetime(2026, 6, 1, 6, 0, tzinfo=UTC)


def rows(hours=24, price=2.0):
    return {NOW + QUARTER * i: price for i in range(hours * 4)}


def test_solen_er_billigst() -> None:
    slots = {k: 1.0 if k < NOW + timedelta(hours=2) else 2.0 for k in rows()}
    sun = {NOW + timedelta(hours=6) + QUARTER * i: 1.0 for i in range(8)}  # 4 kW i to timer
    shape = flat(1, 2)
    assert Prices(slots).best(NOW, shape, UTC)["start"] == NOW
    best = Prices(slots, sun).best(NOW, shape, UTC)
    assert best["start"] == NOW + timedelta(hours=6) and best["cost"] == 0
    # Får man lige så meget for den, er der intet at vinde ved at bruge den selv
    assert Prices(slots, sun, 1.5).best(NOW, shape, UTC)["start"] == NOW
    both = Prices(slots, sun, 0.5)
    assert both.cost(NOW + timedelta(hours=6), flat(1, 8)) == pytest.approx(4 * 0.5 + 4 * 2)
    assert both.free(NOW + timedelta(hours=6), flat(1, 8)) == pytest.approx(0.5)
    assert both.live(NOW + timedelta(hours=6), 8000) == pytest.approx(1.25)
    assert both.live(NOW, 8000) == 1


def test_ikke_det_hele_paa_en_gang() -> None:
    book, prices = Book(), Prices({**rows(), **{NOW + QUARTER * i: 1.0 for i in range(16)}})
    wash = book.save_machine({"name": "Vask", "kind": "washer", "hours": 1, "kwh": 4})
    dry = book.save_machine({"name": "Tør", "kind": "dryer", "hours": 1, "kwh": 4})
    book.plan(wash, NOW, False, NOW)
    assert book.best(dry, prices, NOW, UTC)["start"] == NOW
    book.set_settings({"limit": 6})
    assert book.best(dry, prices, NOW, UTC)["start"] == NOW + timedelta(hours=1)
    assert book.best(wash, prices, NOW, UTC)["start"] == NOW  # sin egen plan er ikke i vejen
    short = Prices({k: v for k, v in rows().items() if k < NOW + timedelta(hours=1)})
    assert book.best(dry, short, NOW, UTC)["start"] == NOW  # hellere samtidig end slet ikke
    book.cancel(wash)
    assert book.best(dry, prices, NOW, UTC)["start"] == NOW


def test_solen_kan_kun_bruges_en_gang() -> None:
    sun = {NOW + timedelta(hours=6) + QUARTER * i: 1.0 for i in range(8)}
    book, prices = Book(), Prices(rows(), sun)
    wash = book.save_machine({"name": "Vask", "kind": "washer", "hours": 1, "kwh": 4})
    dry = book.save_machine({"name": "Tør", "kind": "dryer", "hours": 1, "kwh": 4})
    book.plan(wash, NOW + timedelta(hours=6), False, NOW)
    best = book.best(dry, prices, NOW, UTC)
    assert best["start"] == NOW + timedelta(hours=7) and best["cost"] == 0


def car(**more):
    raw = {"name": "Bil", "kind": "car", "battery": "sensor.bil", "size": 60, "power": 11}
    return {**raw, "target": 80, "ready": "07:00", **more}


def test_bilen_lader_kun_det_der_mangler() -> None:
    book = Book()
    key = book.save_machine(car())
    assert book.usual(key)["kwh"] == 40  # intet kendt om batteriet endnu
    book.levels[key] = 50
    assert book.usual(key)["kwh"] == 20 and book.usual(key)["hours"] == pytest.approx(1.82)
    book.levels[key] = 95
    assert book.usual(key)["kwh"] == 0.1
    assert Book.restore(book.dump()).machines[key]["target"] == 80
    old = book.dump()
    for name in ("battery", "size", "power", "target", "charging"):
        del old["machines"][key][name]
    assert Book(old).machines[key]["target"] == 80


async def test_bilen_stopper_selv(hass, entry) -> None:  # noqa: F811
    mate = entry.runtime_data
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    async_mock_service(hass, "switch", "turn_on")
    off = async_mock_service(hass, "switch", "turn_off")
    hass.states.async_set("switch.lader", "off")
    hass.states.async_set("sensor.bil", "60", {"unit_of_measurement": "%"})
    mate.book.set_settings({"phones": ["mobile_app_a"]})
    key = mate.book.save_machine(car(starter="switch.lader", tell=True))
    await mate.changed()
    assert mate.public()["machines"][0]["level"] == 60
    await mate.begin(key)
    hass.states.async_set("sensor.bil", "79", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert not off
    hass.states.async_set("sensor.bil", "80", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert off[0].data["entity_id"] == "switch.lader" and len(sent) == 1
    hass.states.async_set("sensor.bil", "81", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert len(off) == 1
    await mate.begin(key)  # over målet: så er det et bevidst valg, og den får lov
    hass.states.async_set("sensor.bil", "90", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert len(off) == 1


async def test_bilen_proever_igen_naar_stikket_ikke_svarer(hass, entry) -> None:  # noqa: F811
    mate, tries = entry.runtime_data, []
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    async_mock_service(hass, "switch", "turn_on")

    async def turn_off(call) -> None:
        tries.append(call)
        if len(tries) == 1:
            raise HomeAssistantError("svarer ikke")

    hass.services.async_register("switch", "turn_off", turn_off)
    hass.states.async_set("switch.lader", "off")
    hass.states.async_set("sensor.bil", "60", {"unit_of_measurement": "%"})
    mate.book.set_settings({"phones": ["mobile_app_a"]})
    key = mate.book.save_machine(car(starter="switch.lader", tell=True))
    await mate.changed()
    await mate.begin(key)
    hass.states.async_set("sensor.bil", "80", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert len(tries) == 1 and not sent and mate.book.machines[key]["charging"]
    hass.states.async_set("sensor.bil", "81", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    assert len(tries) == 2 and len(sent) == 1 and not mate.book.machines[key]["charging"]


async def test_rejse_gaester_og_sparet(hass, entry) -> None:  # noqa: F811
    mate = entry.runtime_data
    prices(hass)
    hass.config.language = "da"
    mate.book.set_settings({"price": "sensor.elpris"})
    raw = {"name": "Opvasker", "kind": "dishwasher", "hours": 2, "kwh": 1}
    key = mate.book.save_machine(raw)
    await mate.changed()
    assert "senest kl. 14:30" in mate.party({})[0]
    mate.book.plan(key, mate.now + timedelta(hours=2), False, mate.now)
    assert await mate.trip(True) == ["Planer for Opvasker er stoppet"]
    assert mate.book.machines[key]["plan"] is None and mate.book.paused
    assert Book(mate.book.dump()).paused
    assert await mate.trip(False) == [] and not mate.book.paused
    mate.book.started(key, mate.prices, mate.now + timedelta(hours=2), mate.zone)
    (row,) = mate.for_saved()
    assert row["guess"] and row["month"] == row["year"] == pytest.approx(46 / 24 - 1, 0.01)
    mate.book.remove_run(mate.book.runs[0]["id"])
    assert mate.for_saved()[0]["month"] == 0


async def test_kom_i_gang(hass, entry) -> None:  # noqa: F811
    mate = entry.runtime_data
    prices(hass)
    (row,) = mate.setup()
    assert row["id"] == "price" and not row["done"]
    await mate.use_setup(["price"])
    assert mate.book.settings["price"] == "sensor.elpris" and mate.setup()[0]["done"]
    for name in ("A", "B"):
        mate.book.save_machine({"name": name, "daily": True})
    await mate.use_setup(["limit"])
    assert mate.book.settings["limit"] == 6


async def test_stemmen(hass, entry) -> None:  # noqa: F811
    mate = entry.runtime_data
    hass.config.language = "da"
    assert "kender ikke" in await mate.spoken("price", {})
    prices(hass)
    mate.book.set_settings({"price": "sensor.elpris"})
    await mate.changed()
    assert "2,00" in await mate.spoken("price", {})
    assert "ikke i WattMate" in await mate.spoken("washer", {})
    raw = {"name": "Vaskemaskine", "kind": "washer", "hours": 2, "kwh": 1}
    key = mate.book.save_machine(raw)
    assert "kl. 14:00" in await mate.spoken("washer", {})
    assert "kan ikke selv" in await mate.spoken("start", {"machine": "vaskemaskinen"})
    hass.states.async_set("switch.vask", "off")
    mate.book.save_machine({**raw, "id": key, "starter": "switch.vask"})
    assert "starter kl. 14:00" in await mate.spoken("start", {"machine": "vaskemaskinen"})
    assert mate.book.machines[key]["plan"]["auto"]


async def test_prognosen(hass, entry, monkeypatch) -> None:  # noqa: F811
    mate = entry.runtime_data
    prices(hass)
    mate.book.set_settings({"price": "sensor.elpris"})
    await mate.changed()

    async def sun(_hass):
        return {"2026-12-28T12:00:00+01:00": 1000, "2026-12-28T12:30:00+01:00": 1300}

    monkeypatch.setattr(house, "forecast", sun)
    await mate.find_house()
    data = mate.public()
    assert data["solar"] and max(h["sun"] for h in data["hours"]) == 2  # 2,3 kWh minus husets 300 W
    mate.book.set_settings({"solar": False})
    await mate.changed()
    assert not mate.public()["solar"]

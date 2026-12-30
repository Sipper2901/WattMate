"""Elbilens ladeplan: de billigste timer før næste tur, og laderen, der bliver tændt og slukket."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
import voluptuous as vol
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from pytest_homeassistant_custom_component.common import async_mock_service
from test_integration import ask, entry, prices  # noqa: F401

from custom_components.wattmate import drive
from custom_components.wattmate.book import Book, BookError
from custom_components.wattmate.prices import QUARTER, Prices

NOW = datetime(2026, 6, 1, 18, 0, tzinfo=UTC)  # en mandag
HOUR = timedelta(hours=1)
CPH = ZoneInfo("Europe/Copenhagen")


def hours(*each: float) -> Prices:
    return Prices({NOW + HOUR * h + QUARTER * q: p for h, p in enumerate(each) for q in range(4)})


def lay(rates, kwh, power=10, until=6, **more):
    return drive.plan(rates, NOW, NOW + HOUR * until, kwh, power, UTC, **more)


def test_de_billigste_timer() -> None:
    found = lay(hours(5, 1, 4, 2, 5, 3), 20)
    assert [(p["start"], p["end"]) for p in found["parts"]] == [
        (NOW + HOUR, NOW + HOUR * 2), (NOW + HOUR * 3, NOW + HOUR * 4)]  # fmt: skip
    assert found["cost"] == 30 and found["direct"] == 60
    assert not found["now"] and not found["short"] and not found["guess"]


def test_i_et_stykke_og_en_halv_time() -> None:
    rates = hours(5, 1, 4, 2, 5, 3)
    (one,) = lay(rates, 20, split=False)["parts"]
    assert (one["start"], one["end"]) == (NOW + HOUR, NOW + HOUR * 3)
    # Den halve time ligger op ad den billigste
    (one,) = lay(hours(5, 3, 1, 9, 9, 9), 15)["parts"]
    assert (one["start"], one["end"]) == (NOW + HOUR * 1.5, NOW + HOUR * 3)
    assert sum(p["kwh"] for p in lay(rates, 13)["parts"]) == pytest.approx(13)


def test_kan_ikke_naas_og_lad_nu() -> None:
    found = lay(hours(5, 1), 30, until=2)
    assert found["now"] and found["short"] == 10 and len(found["parts"]) == 1
    rush = lay(hours(5, 1, 1, 1), 10, until=4, rush=True, quiet=(18 * 60, 19 * 60))
    assert rush["now"] and rush["cost"] == 50
    assert not lay(hours(5, 1), 0, until=2)["parts"]


def test_stille_timer_og_ukendte_priser() -> None:
    found = lay(hours(1, 1, 3, 4), 10, until=4, quiet=(18 * 60, 20 * 60))
    assert found["parts"][0]["start"] == NOW + HOUR * 2
    late = lay(hours(9, 1), 20, until=8)
    assert late["guess"] and late["cost"] is None and not late["now"]
    none = lay(Prices({}), 10, until=8)
    assert none["guess"] and none["parts"][0]["start"] == NOW


def test_hele_perioder_med_skaeve_tider() -> None:
    now = NOW + timedelta(minutes=7)
    for split in (True, False):
        found = drive.plan(hours(1, 2, 3), now, NOW + HOUR * 3, 5, 10, UTC, split)
        assert found["parts"][0]["start"] == now and found["now"]
        assert sum(p["kwh"] for p in found["parts"]) == pytest.approx(5)


def test_naeste_tur() -> None:
    days = [7 * 60] * 5 + [None, None]
    assert drive.departure(days, None, NOW, UTC) == datetime(2026, 6, 2, 7, tzinfo=UTC)
    friday = datetime(2026, 6, 5, 8, tzinfo=UTC)
    assert drive.departure(days, None, friday, UTC) == datetime(2026, 6, 8, 7, tzinfo=UTC)
    home = {"day": "2026-06-02", "at": None}
    assert drive.departure(days, home, NOW, UTC) == datetime(2026, 6, 3, 7, tzinfo=UTC)
    early = {"day": "2026-06-02", "at": 300}
    assert drive.departure(days, early, NOW, UTC) == datetime(2026, 6, 2, 5, tzinfo=UTC)
    assert drive.departure([None] * 7, None, NOW, UTC) is None
    # Uret stilles frem: kl. 2.30 findes ikke, og det må ikke give en fejl
    night = datetime(2026, 3, 28, 12, tzinfo=UTC)
    assert drive.departure([150] * 7, None, night, CPH) > night


def car(**more):
    raw = {"name": "Bil", "kind": "car", "battery": "sensor.bil", "size": 60, "power": 10}
    raw.update(target=80, starter="switch.lader", smart=True, days=["07:00"] * 7)
    return {**raw, **more}


def test_bilen_i_bogen() -> None:
    book = Book()
    key = book.save_machine(car())
    book.levels[key] = 50
    book.charge(key, hours(*[2] * 13), NOW, UTC)
    assert book.charges[key]["kwh"] == 20
    book.set_tour(key, {"day": "2026-06-02", "at": "06:00", "target": 100}, NOW, UTC)
    book.charge(key, hours(*[2] * 13), NOW, UTC)
    assert book.goal(key) == 100 and book.charges[key]["kwh"] == pytest.approx(33.33)
    book.save_machine(car(id=key, name="Ny"))
    assert book.machines[key]["tour"]["target"] == 100  # følger med, når bilen bliver rettet
    # Når turen er kørt, gælder ugeplanen igen
    book.charge(key, hours(), NOW + HOUR * 12, UTC)
    assert book.machines[key]["tour"] is None and book.goal(key) == 80
    for wrong in ({"day": "2026-05-31", "at": "07:00"}, {"day": "x"}, {"day": "2026-07-01"},
                  {"day": "2026-06-01", "at": "10:00"}):  # fmt: skip
        with pytest.raises(BookError):
            book.set_tour(key, wrong, NOW, UTC)
    again = Book.restore(book.dump()).machines[key]
    assert again["days"] == [420] * 7 and again["smart"] and again["drive"] is None
    other = book.save_machine({"name": "Vask", "kind": "washer", "starter": "switch.a"})
    with pytest.raises(BookError):
        book.set_tour(other, {}, NOW, UTC)
    assert not book.machines[book.save_machine(car(starter="button.x"))]["smart"]
    with pytest.raises(BookError):
        book.save_machine(car(days=["07:00"]))


def test_andre_maskiner_viger() -> None:
    book, rates = Book(), hours(1, 2, 2, 2)
    key = book.save_machine(car(days=["22:00"] * 7))
    book.levels[key] = 65
    book.set_settings({"limit": 11})
    book.charge(key, rates, NOW, UTC)
    assert book.charges[key]["now"]
    dry = book.save_machine({"name": "Tør", "kind": "dryer", "hours": 1, "kwh": 4})
    assert book.best(dry, rates, NOW, UTC)["start"] == NOW + HOUR


def test_uden_batteri_faar_den_det_den_plejer() -> None:
    book = Book()
    key = book.save_machine(car(battery="", kwh=20))
    book.charge(key, hours(1, 1), NOW, UTC)
    assert book.charges[key]["kwh"] == 20
    book.charging(key, True, hours(1, 1), NOW, UTC)
    book.charged(key, HOUR)
    book.charge(key, hours(1, 1), NOW + HOUR, UTC)
    assert book.charges[key]["kwh"] == 10
    run = book.charging(key, False, hours(1, 1), NOW + HOUR, UTC)
    assert run["kwh"] == 10 and run["cost"] == 10
    book.charge(key, hours(), NOW + HOUR * 14, UTC)
    assert book.charges[key]["kwh"] == 20  # en ny dag


async def ready(hass, entry, freezer, **more):  # noqa: F811
    mate = entry.runtime_data
    freezer.move_to("2026-12-28T11:00:00+00:00")
    prices(hass)
    hass.config.language = "da"
    hass.states.async_set("switch.lader", "off")
    hass.states.async_set("sensor.bil", "70", {"unit_of_measurement": "%"})
    mate.book.set_settings({"price": "sensor.elpris", "phones": ["mobile_app_a"]})
    key = mate.book.save_machine(car(days=["20:00"] * 7, **more))
    await mate.changed()
    return mate, key


async def tick(hass, mate, freezer, when: str) -> None:
    freezer.move_to(f"2026-12-28T{when}:05+00:00")
    await mate._cars(mate.now.astimezone(mate.zone))
    await hass.async_block_till_done()


async def test_laderen_foelger_planen(hass, entry, freezer) -> None:  # noqa: F811
    await hass.config.async_set_time_zone("UTC")
    mate, key = await ready(hass, entry, freezer)
    on = async_mock_service(hass, "switch", "turn_on")
    off = async_mock_service(hass, "switch", "turn_off")
    view = mate.public()["machines"][0]["charge"]
    assert view["parts"][0]["start"].startswith("2026-12-28T14:00") and view["reach"] == 80
    await tick(hass, mate, freezer, "12:00")
    assert not on
    await tick(hass, mate, freezer, "14:00")
    assert on[0].data["entity_id"] == "switch.lader"
    hass.states.async_set("sensor.bil", "75", {"unit_of_measurement": "%"})
    await tick(hass, mate, freezer, "14:20")
    assert len(on) == 1 and not off
    hass.states.async_set("sensor.bil", "80", {"unit_of_measurement": "%"})
    await hass.async_block_till_done()
    await tick(hass, mate, freezer, "14:40")
    assert len(off) == 1 and not mate.book.machines[key]["charging"]
    assert mate.book.runs[-1]["machine"] == key  # talt med i forbruget
    hass.states.async_set("sensor.bil", "70", {"unit_of_measurement": "%"})
    await mate.rush(key, True)
    assert len(on) == 2
    mate.book.paused = True
    await tick(hass, mate, freezer, "14:50")
    assert len(off) == 2
    mate.book.paused = False
    await mate.rush(key, True)
    mate.book.save_machine(car(id=key, days=[None] * 7, ready=""))
    await tick(hass, mate, freezer, "14:55")
    assert len(off) == 3 and mate.book.machines[key]["drive"] is None
    with pytest.raises(BookError, match="nodrive"):
        await mate.rush(key, True)


async def test_beskeder_om_bilen(hass, entry, freezer) -> None:  # noqa: F811
    await hass.config.async_set_time_zone("UTC")
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    tries = []

    async def turn_on(call) -> None:
        tries.append(call)
        if len(tries) < 3:
            raise HomeAssistantError("svarer ikke")

    hass.services.async_register("switch", "turn_on", turn_on)
    async_mock_service(hass, "switch", "turn_off")
    hass.states.async_set("binary_sensor.stik", "off")
    mate, key = await ready(hass, entry, freezer, trigger="binary_sensor.stik")
    await mate.tour(key, {"day": "2026-12-28", "at": "21:30", "target": 100})
    await tick(hass, mate, freezer, "20:00")
    assert "Husk at sætte Bil til laderen" in [c.data["title"] for c in sent] and not tries
    await tick(hass, mate, freezer, "20:01")
    assert len(sent) == 1
    hass.states.async_set("binary_sensor.stik", "on")
    for minute in ("20:02", "20:03", "20:04", "20:05"):
        await tick(hass, mate, freezer, minute)
    titles = [c.data["title"] for c in sent]
    assert len(tries) == 3 and titles.count("Laderen svarer ikke") == 1
    assert titles.count("Bil når ikke sit mål") == 1
    assert mate.book.machines[key]["drive"]["on"]


async def test_tjenesten_og_knapperne(hass, entry, freezer, hass_ws_client) -> None:  # noqa: F811
    await hass.config.async_set_time_zone("UTC")
    async_mock_service(hass, "switch", "turn_on")
    async_mock_service(hass, "switch", "turn_off")
    mate, key = await ready(hass, entry, freezer)

    async def call(**data) -> None:
        await hass.services.async_call("wattmate", "set_departure", data, blocking=True)

    await call(machine="Bil", at="2026-12-28 18:00:00", target=90)
    assert mate.book.machines[key]["tour"] == {"day": "2026-12-28", "at": 1080, "target": 90}
    assert mate.book.charges[key]["until"].hour == 18
    await call(machine="Bil", day="2026-12-28")
    assert mate.book.charges[key]["until"].date() == date(2026, 12, 29)
    await call(machine="Bil")
    assert mate.book.machines[key]["tour"] is None
    with pytest.raises(ServiceValidationError):
        await call(machine="Bil", at="2026-12-27 18:00:00")
    with pytest.raises(vol.Invalid):
        await call(machine="Bil", at="2026-12-29 18:00:00", day="2026-12-29")
    mate.book.save_machine({"name": "Vask", "kind": "washer"})
    with pytest.raises(ServiceValidationError):
        await call(machine="Vask")
    client = await hass_ws_client(hass)
    assert (await ask(client, "rush", {"id": key, "on": True}))["success"]
    assert mate.public()["machines"][0]["charge"]["rush"]
    tour = {"id": key, "day": "2026-12-29", "at": "09:00", "target": ""}
    assert (await ask(client, "tour", tour))["success"]


async def test_bilen_uden_kontakt_bruger_ugeplanen(hass, entry, freezer) -> None:  # noqa: F811
    """Uden en kontakt til laderen siger WattMate bare, hvornår den skal startes."""
    await hass.config.async_set_time_zone("UTC")
    mate, _ = await ready(hass, entry, freezer, starter="")
    row = mate.public()["machines"][0]
    assert row["charge"] is None and row["best"]["start"].startswith("2026-12-28T14:00")

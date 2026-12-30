"""Husbatteriet, skjult strømforbrug og næsten gratis strøm."""

import json
import random
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from itertools import product
from unittest.mock import patch

import pytest
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import (
    async_capture_events,
    async_mock_service,
)
from test_integration import ask, entry, prices  # noqa: F401

from custom_components.wattmate.battery import doing, plan
from custom_components.wattmate.book import Book, BookError
from custom_components.wattmate.left import left_on
from custom_components.wattmate.prices import QUARTER, Prices
from custom_components.wattmate.usage import (
    HOUR,
    against_last_year,
    always,
    grown,
    hidden,
    night,
    usual_day,
)

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
SETUP = {"size": 10.0, "power": 5.0, "loss": 10.0, "keep": 0.0, "wear": 0.0}


def made(rows, sun=None, sell=0.0):
    slots = {NOW + timedelta(hours=h) + QUARTER * i: p
             for h, p in enumerate(rows) for i in range(4)}  # fmt: skip
    more = {NOW + timedelta(hours=h) + QUARTER * i: k / 4
            for h, k in (sun or {}).items() for i in range(4)}  # fmt: skip
    return Prices(slots, more, sell)


def test_lader_billigt_og_bruger_dyrt() -> None:
    found = plan(made([1, 1, 2, 5, 5, 2]), NOW, SETUP, 0, dict.fromkeys(range(24), 3.0), UTC)
    assert [p["what"] for p in found["parts"]] == ["charge", "use"]
    charge, use = found["parts"]
    # 6 kWh til de to dyre timer, og 10 % går tabt på vejen
    # Resten er bedre brugt til 2 kr. end købt til 1,11 kr. og gemt
    assert charge["price"] == 1 and 4 < use["price"] < 5
    assert use["kwh"] == charge["kwh"] > 6
    assert found["gain"] > 0
    assert doing(found, NOW) == "charge" and doing(found, NOW + timedelta(hours=3)) == "use"
    assert doing(found, NOW + timedelta(hours=9)) == doing(None, NOW) == "rest"


def test_flad_pris_reserve_slid_og_sol() -> None:
    use = dict.fromkeys(range(24), 3.0)
    assert plan(made([2] * 12), NOW, SETUP, 0, use, UTC)["parts"] == []
    # Tabet og sliddet skal tjenes hjem
    assert plan(made([2, 2, 2.1, 2.1]), NOW, SETUP, 0, use, UTC)["parts"] == []
    assert plan(made([1, 1, 3, 3]), NOW, {**SETUP, "wear": 5}, 0, use, UTC)["parts"] == []
    # Reserven bliver ikke rørt
    kept = plan(made([5, 5, 5, 1]), NOW, {**SETUP, "keep": 50}, 50, use, UTC)
    assert not [p for p in kept["parts"] if p["what"] == "use"]
    # Solen, der ellers var blevet solgt for ingenting, bliver gemt
    sunny = plan(made([2] * 6, {1: 4}), NOW, SETUP, 0, use, UTC)
    assert sunny["parts"][0]["what"] == "charge" and sunny["gain"] > 5
    assert plan(Prices(), NOW, SETUP, 0, use, UTC) is None


def test_mod_alle_muligheder() -> None:
    """Planen skal være lige så god som den bedste af alle planer, prøvet én for én."""
    luck = random.Random(7)
    setup = {"size": 2.5, "power": 2.5, "loss": 10.0, "keep": 0.0, "wear": 0.1}
    step = 2.5 / 4
    for _ in range(12):
        rows = [round(luck.uniform(-0.5, 4), 2) for _ in range(5)]
        use = {h: luck.choice([0, 0.625, 1.25, 5]) for h in range(24)}
        found, last, best = plan(made(rows), NOW, setup, 50, use, UTC), None, 0.0
        last = max(0.0, min(rows)) * 0.9
        for moves in product(range(-4, 5), repeat=5):
            n, cost = 2, 0.0
            for h, m in enumerate(moves):
                n += m
                if not 0 <= n <= 4:
                    break
                kwh = abs(m) * step
                if m > 0:
                    cost += kwh / 0.9 * rows[h]
                elif m:
                    home = min(kwh, use[12 + h])
                    cost -= home * rows[h] + (kwh - home) * min(0, rows[h]) - kwh * 0.1
            else:
                best = max(best, (n - 2) * step * last - cost)
        assert found["gain"] == pytest.approx(best, abs=0.011)


def test_indstillinger() -> None:
    book = Book()
    book.set_settings({"battery": {"size": "10", "power": "", "loss": "", "sensor": "sensor.a"}})
    mine = book.settings["battery"]
    assert list(mine.values()) == [10, 3.3, 10, 10, 0, "sensor.a"]
    assert Book.restore(book.dump()).settings == book.settings
    for bad in ({"size": "x"}, {"size": 500}, {"size": 5, "loss": 90}):
        with pytest.raises(BookError):
            book.set_settings({"battery": bad})
    book.set_settings({"battery": {"size": ""}, "free_to": "0,05", "free": False})
    assert book.settings["battery"] is None and book.settings["free_to"] == 0.05


def test_skjult_forbrug() -> None:
    end = NOW.timestamp() // HOUR * HOUR
    fridge = {end - HOUR * i: 0.06 if i % 2 else 0.02 for i in range(1, 24 * 8)}
    box = {end - HOUR * i: 0.012 + (0.1 if i % 24 < 5 else 0) for i in range(1, 24 * 8)}
    assert always(fridge, NOW) == 40 and always(box, NOW) == 12
    assert always(dict(list(box.items())[:50]), NOW) is None  # målt for kort tid
    house = {h: fridge[h] + box[h] + 0.05 for h in box}
    price = dict.fromkeys(box, 2.0)
    rows = [("Køl", fridge), ("Boks", box), ("Slukket", dict.fromkeys(box, 0.0))]
    found = hidden(house, rows, price, NOW)
    assert [(r["name"], r["watts"]) for r in found["rows"]] == [("Køl", 40), ("Boks", 12)]
    assert found["rows"][1]["cost"] == pytest.approx(12 * 8.76 * 2, abs=0.01)
    assert 45 <= found["rest"]["watts"] <= 55 and found["house"]["watts"] > 90
    assert hidden({}, [], {}, NOW) is None
    assert usual_day(house, NOW)[NOW.hour] > 0


def test_mere_hele_doegnet() -> None:
    end = NOW.timestamp() // HOUR * HOUR
    new = {end - HOUR * i: 0.15 if i < 24 * 9 else 0.06 for i in range(1, 24 * 40)}
    assert grown(new, NOW) == (150, 60)
    row = hidden(new, [("TV", new)], {}, NOW)
    assert row["house"]["more"] == 90 and row["rows"][0]["more"] == 90
    assert grown({h: 0.15 for h in new}, NOW) is None
    assert grown(dict(list(new.items())[: 24 * 20]), NOW) is None  # ikke målt dengang
    # 40 W mere er ikke noget særligt i et hus, der altid bruger 500 W
    assert grown({h: k + 0.44 if k < 0.1 else 0.55 for h, k in new.items()}, NOW) is None
    book, day = Book(), NOW.date()
    found = {"": ("", 150, 60), "sensor.tv": ("TV", 100, 5)}
    assert book.more_always(found, day) == ["", "sensor.tv"]
    book = Book(json.loads(json.dumps(book.dump())))
    assert book.more_always(found, day) == []
    assert book.more_always({}, day) == [] and book.more_always(found, day) == []
    assert book.more_always({"": ("", 200, 60)}, day) == [""]  # endnu mere
    assert book.more_always(found, day + timedelta(days=40)) == ["", "sensor.tv"]


def test_sidste_nat() -> None:
    now = NOW.replace(hour=9)
    end = now.replace(hour=6, minute=0, second=0, microsecond=0).timestamp()
    house = {end + HOUR * i: 0.5 if i in range(-7, 0) else 3.0 for i in range(-40, 3)}
    tv = {h: 0.1 for h in house}
    price = dict.fromkeys(house, 2.0)
    found = night(house, [("TV", tv), ("Slukket", {})], price, now)
    assert found["house"] == {"name": "", "kwh": 3.5, "cost": 7.0}
    assert [r["kwh"] for r in found["rows"]] == [0.7]
    assert found["rest"] == {"name": "", "kwh": 2.8, "cost": 5.6}
    assert found["day"] == f"{now:%Y-%m-%d}"
    early = night(house, [], {}, now.replace(hour=5))  # natten er ikke slut endnu
    assert early["day"] < found["day"] and early["house"]["cost"] is None and not early["rest"]
    assert night({}, [], {}, now) is None


def test_aaret_mod_aaret_foer() -> None:
    now = NOW.replace(year=2028, month=3, day=10)
    first = now.date() - timedelta(days=720)
    days = {first + timedelta(days=i): 10.0 if i < 355 else 8.0 for i in range(720)}
    price = {now.timestamp() - HOUR: 2.0}
    found = against_last_year(days, price, now)
    assert found["days"] in (353, 354, 355) and found["cost"] < 0
    assert sum(m["now"] for m in found["months"]) == pytest.approx(found["now"])
    assert found["now"] < found["before"] and len(found["months"]) in (12, 13)
    months = [m["month"] for m in found["months"]]
    assert months == sorted(months) and "2028-02" in months  # også med en skuddag
    assert against_last_year(days, {}, now)["cost"] is None
    few = {d: k for d, k in days.items() if d > now.date() - timedelta(days=380)}
    assert against_last_year(few, price, now) is None and against_last_year({}, price, now) is None


def test_glemt_taendt() -> None:
    end = NOW.timestamp() // HOUR * HOUR
    # Et strygejern, der er tændt en time hver tredje dag, og nu i fem timer
    iron = {end - HOUR * i: 1.0 if i % 72 == 30 or i <= 5 else 0.0 for i in range(1, 24 * 40)}
    assert left_on(iron, NOW) == {"start": end - 5 * HOUR, "ran": 5, "usual": 1, "watts": 1000}
    # Et tv, der kører fem timer hver aften, er ikke glemt efter fem timer, men efter otte
    tv = {end - HOUR * i: 0.1 if i % 24 in range(1, 6) else 0.0 for i in range(1, 24 * 40)}
    assert left_on(tv, NOW) is None
    assert left_on({h: 0.1 if h >= end - 9 * HOUR else k for h, k in tv.items()}, NOW)["usual"] == 5
    # Et køleskab er altid tændt, og en ny måler kender vi ikke endnu
    fridge = {end - HOUR * i: 0.06 if i % 2 else 0.02 for i in range(1, 24 * 40)}
    assert left_on(fridge, NOW) is None
    assert left_on({h: k for h, k in iron.items() if h > end - 10 * 24 * HOUR}, NOW) is None
    assert left_on({}, NOW) is None
    assert left_on({h: k for h, k in iron.items() if h != end - HOUR}, NOW) is None


async def test_besked_om_glemt_taendt(hass, entry, freezer) -> None:  # noqa: F811
    mate, sent = entry.runtime_data, async_mock_service(hass, "notify", "mobile_app_a")
    hass.config.language = "da"
    mate.book.set_settings({"phones": ["mobile_app_a"]})
    row = {"name": "Strygejern", "start": 1000.0, "ran": 5, "usual": 1, "watts": 1000}
    where = "custom_components.wattmate.coordinator.forgotten"

    async def look(found) -> int:
        with patch(where, return_value=found):
            await mate._left(mate.now)
        await hass.async_block_till_done()
        return len(sent)

    assert await look({"sensor.a": row}) == 1
    assert sent[0].data["title"] == "Er Strygejern glemt tændt?"
    assert sent[0].data["message"].endswith("Den plejer højst at køre en time ad gangen.")
    assert await look({"sensor.a": {**row, "ran": 6}}) == 1  # den samme gang
    assert Book(json.loads(json.dumps(mate.book.dump()))).left == {"sensor.a": 1000.0}
    assert await look({}) == 1 and not mate.book.left
    assert await look({"sensor.a": {**row, "start": 9000.0, "usual": 0}}) == 2
    with patch(where, side_effect=OSError):
        await mate._left(mate.now)
    mate.book.set_settings({"left": False})
    assert await look({"sensor.b": row}) == 2


async def test_besked_om_mere_hele_doegnet(hass, entry, freezer) -> None:  # noqa: F811
    mate, sent = entry.runtime_data, async_mock_service(hass, "notify", "mobile_app_a")
    hass.config.language, hass.config.currency = "da", "DKK"
    mate.book.set_settings({"phones": ["mobile_app_a"]})
    found = {"": ("", 150.4, 60.0), "sensor.tv": ("TV", 100.0, 5.0)}
    where = "custom_components.wattmate.coordinator.growing"
    with patch(where, return_value=found):
        await mate._grown(mate.now)
        await mate._grown(mate.now)
    await hass.async_block_till_done()
    assert len(sent) == 1
    text = sent[0].data["message"]
    assert "Hele huset: 150 W mod 60 W" in text and "TV: 100 W mod 5 W" in text
    with patch(where, side_effect=OSError):
        await mate._grown(mate.now)  # statistikken må ikke vælte resten
    mate.book.grown = {}
    mate.book.set_settings({"grow": False})
    with patch(where, return_value=found):
        await mate._grown(mate.now)
    await hass.async_block_till_done()
    assert len(sent) == 1


async def test_gratis_stroem_og_batteri(hass, entry, freezer, hass_ws_client) -> None:  # noqa: F811
    mate, ws = entry.runtime_data, await hass_ws_client(hass)
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    asked = async_capture_events(hass, "wattmate_battery")
    await hass.config.async_update(currency="DKK")
    start = dt_util.start_of_local_day()
    rows = [{"t": (start + timedelta(hours=h)).isoformat(), "p": p}
            for h, p in enumerate([2] * 13 + [-0.2, 0.05, 1] + [4] * 4 + [2] * 4)]  # fmt: skip
    hass.states.async_set("sensor.elpris", "2", {"prices": rows, "unit_of_measurement": "kr/kWh"})
    hass.states.async_set("sensor.batteri", "20")
    more = {"size": 10, "power": 5, "sensor": "sensor.batteri"}
    settings = {"price": "sensor.elpris", "phones": ["mobile_app_a"], "battery": more}
    assert (await ask(ws, "settings", {"settings": settings}))["success"]
    local = mate.now.astimezone(mate.zone)
    for _ in range(2):
        await mate._free(local)
    assert len(sent) == 1 and sent[0].data["title"] == "Power costs less than nothing"
    assert "13:00–15:00" in sent[0].data["message"]
    assert [r["icon"] for r in mate.week()] == ["⚡"]
    # Batteriet venter til kl. 13 og bliver bedt om det én gang
    await mate._battery(local)
    assert mate.battery["level"] == 20 and [p["what"] for p in mate.battery["parts"]][:2] == [
        "use",
        "charge",
    ]
    freezer.move_to("2026-12-28T12:00:00+00:00")
    for _ in range(2):
        await mate._battery(mate.now.astimezone(mate.zone))
    await hass.async_block_till_done()
    assert [e.data["do"] for e in asked] == ["use", "charge"]
    assert mate.public()["battery"]["now"] == "charge"
    # Grænsen kan være ens egen, og beskeden kan slås fra
    await ask(ws, "settings", {"settings": {"free_to": "-1"}})
    assert mate.free_times() == []
    await ask(ws, "settings", {"settings": {"free_to": "", "free": False}})
    assert mate.free_times() == [] and mate.free_to == 0.1


async def test_fortryd_og_soeg(hass, entry, hass_ws_client) -> None:  # noqa: F811
    mate, ws = entry.runtime_data, await hass_ws_client(hass)
    prices(hass)
    await ask(ws, "settings", {"settings": {"price": "sensor.elpris"}})
    row = {"name": "Vask", "kind": "washer", "hours": 1, "kwh": 1}
    assert (await ask(ws, "machine", {"machine": row}))["success"]
    [key] = mate.book.machines
    mate.book.started(key, mate.prices, mate.now - timedelta(minutes=30), mate.zone)
    await mate.changed()
    machines, runs, saved = deepcopy((mate.book.machines, mate.book.runs, mate.book.saved))
    run = (await ask(ws, "remove_run", {"id": runs[0]["id"]}))["result"]["undo"]
    assert not mate.book.runs and await mate.undo(run)
    assert (mate.book.runs, mate.book.saved) == (runs, saved)
    gone = (await ask(ws, "remove_machine", {"id": key}))["result"]["undo"]
    assert not mate.book.machines and await mate.undo(gone)
    assert mate.book.machines == machines
    assert not await mate.undo(gone)
    assert {r["text"] for r in mate.find()} == {"Vask"}


async def test_uden_priser_er_der_ingen_plan(hass, entry) -> None:  # noqa: F811
    mate = entry.runtime_data
    mate.book.set_settings({"battery": {"size": 10}})
    mate.prices.slots.clear()
    mate.plan_battery()
    assert mate.public()["battery"] is None

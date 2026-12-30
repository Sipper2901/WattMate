"""Tilfældige handlinger. Uanset rækkefølgen skal backuppen kunne læses igen."""

from __future__ import annotations

import json
import random
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.wattmate.book import KINDS, SETTINGS, Book, BookError
from custom_components.wattmate.prices import QUARTER, Prices

START = datetime(2026, 12, 30, tzinfo=UTC)
LEFT_OUT = ("plan", "run", "last", "cycle", "told", "odd", "calm", "charging", "sheet",
            "drive", "tour")  # fmt: skip


def _machine(rnd: random.Random) -> dict:
    return {
        "name": rnd.choice(["Vask", "Bil", "x" * 79 + " y"]), "kind": rnd.choice(list(KINDS)),
        "hours": rnd.choice(["", "0,25", 24]), "kwh": rnd.choice(["", "0,01", 1.23456]),
        "meter": rnd.choice(["", "sensor.a"]), "starter": rnd.choice(["", "switch.a", "script.b"]),
        "program": "Bomuld 40", "chooser": rnd.choice(["", "select.p"]),
        "trigger": rnd.choice(["", "binary_sensor.d"]), "auto": True,
        "ready": rnd.choice([None, "00:00", "23:59"]), "daily": rnd.random() < 0.5,
        "watts": rnd.choice(["", 1.55]), "pause": rnd.choice(["", 1.9]), "target": 80.5,
        "days": rnd.choice([[], ["07:00"] * 5 + ["", None]]), "smart": rnd.random() < 0.7,
        "split": rnd.random() < 0.5, "size": rnd.choice(["", 60]),
        "battery": rnd.choice(["", "sensor.b"]), "power": rnd.choice(["", 11, 3.7]),
        **({"quiet_from": "22:00", "quiet_to": "06:30"} if rnd.random() < 0.5 else {}),
    }  # fmt: skip


def _settings(rnd: random.Random) -> dict:
    flow = {"id": "sensor.v", "kind": "water", "price": rnd.choice([None, 0, 70.12345]),
            "drain": rnd.choice([None, 0, 30]), "budget": rnd.choice([None, 500])}  # fmt: skip
    everything = {
        "vat": 25, "extra": rnd.choice(["-0,1", 0.123456]), "budget": 900, "morning": 7.9,
        "tariffs": [{"from": "17:00", "to": "00:00", "price": "0,5", "season": "winter"}],
        "deal": rnd.choice([None, {"supplier": "a_b", "product": "", "name": " x ", "own": 0}]),
        "battery": rnd.choice([None, {"size": 10}, {"size": 0}, {"size": 7.7, "keep": 0}]),
        "cheap_to": rnd.choice([None, 0]), "dear_from": rnd.choice([None, 2]), "free_to": -0.5,
        "colors": rnd.choice([[], ["#ABCDEF", "#000000", "#ffffff"]]), "flows": [flow],
        "meters": [{"id": "sensor.a", "name": "A"}, {"id": "sensor.a", "name": "B"}],
        "periods_each": ["year", "day", "nej"], "green": rnd.choice(["", "mix", "green"]),
        "things": [{"name": "Spa", "watts": 2000, "minutes": 60, "litres": "1,5", "hot": True}],
        "hot": rnd.choice(["", "heat", "pump"]), "hot_price": rnd.choice([None, 0, 0.8123]),
        "left": rnd.random() < 0.5,
        "grow": rnd.random() < 0.5, "house": rnd.choice(["", "-", "sensor.hus"]),
    }  # fmt: skip
    return {k: everything[k] for k in rnd.sample(list(everything), 5)}


def _step(rnd: random.Random, book: Book, prices: Prices, now: datetime) -> None:
    key = rnd.choice([*book.machines, "findes_ikke"])
    program = rnd.choice(["", "Bomuld 40"])
    what = rnd.randint(0, 17)
    if what == 0:
        book.save_machine(_machine(rnd))
    elif what == 1:
        book.save_machine({**_machine(rnd), "id": key})
    elif what == 2:
        book.remove_machine(key)
    elif what == 3:
        book.started(key, prices, now, UTC)
    elif what == 4:
        book.set_settings(_settings(rnd))
    elif what == 5 and book.runs:
        book.remove_run(rnd.choice(book.runs)["id"])
    elif what == 6:
        book.plan(key, now + timedelta(hours=1), rnd.random() < 0.5, now, program)
    elif what == 7:
        new = rnd.choice(["run", "pause", "finished", "ready"])
        book.cycle(key, rnd.choice([None, "run", "ready"]), new, "eco_50", prices, now, UTC)
    elif what == 8:
        book.due(now)
        book.calm(key, now)
        book.favourite(key, program)
    elif what == 14:
        book.charging(key, rnd.random() < 0.5, prices, now, UTC)
        book.charged(key, timedelta(minutes=5))
    elif what == 15:
        book.levels = {k: rnd.uniform(0, 100) for k in book.machines if rnd.random() < 0.7}
        for one in book.machines:
            book.charge(one, prices, now, UTC)
    elif what == 16:
        day = now.date() + timedelta(days=rnd.randint(-1, 8))
        tour = {
            "day": day.isoformat(),
            "at": rnd.choice(["", "07:15"]),
            "target": rnd.choice(["", 95]),
        }
        book.set_tour(key, tour, now, UTC)
    else:
        total, value = rnd.random() < 0.5, rnd.choice([None, 0, 5, 900.5, 2100, 1e9])
        for one in book.machines:
            book.measure(one, value, total, prices, now)
            book.finished(one, prices, now, UTC)
            book.check(one, now)


def _kept(book: Book) -> dict:
    """Det, en backup skal have med. En plan kan være forældet og kommer ikke med."""
    data = json.loads(json.dumps(book.dump()))
    machines = {
        k: {n: v for n, v in m.items() if n not in LEFT_OUT} for k, m in data["machines"].items()
    }
    return {"machines": machines, **{k: data[k] for k in ("runs", "settings", "saved")}}


@pytest.mark.parametrize("seed", range(40))
def test_backuppen_kan_altid_laeses(seed: int) -> None:
    rnd, book, now = random.Random(seed), Book(zone=UTC), START
    for n in range(200):
        now += timedelta(minutes=rnd.choice([1, 4, 20, 700]))
        prices = Prices({now.replace(minute=0) + QUARTER * i: rnd.uniform(-1, 4) for i in range(9)})
        try:
            _step(rnd, book, prices, now)
        except BookError:
            continue
        if n % 5 == 0:
            copy = Book.restore(json.loads(json.dumps(book.dump())))
            assert _kept(copy) == _kept(book)
            assert set(copy.settings) == set(SETTINGS)
            json.dumps(book.public(prices, now, UTC))

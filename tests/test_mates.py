"""Samspillet med de andre Mate-apps og advarslen om for stort forbrug."""

from datetime import UTC, datetime, timedelta

from pytest_homeassistant_custom_component.common import async_capture_events
from test_integration import entry, prices  # noqa: F401

from custom_components.wattmate import mates
from custom_components.wattmate.book import Book

DAY = datetime(2026, 12, 1, 8, tzinfo=UTC)


def machine(uses, kind="washer") -> tuple[Book, str, list]:
    book = Book()
    key = book.save_machine({"name": "Vask", "kind": kind, "meter": "sensor.vask"})
    return book, key, run(book, key, uses)


def run(book, key, uses, start=0) -> list:
    found = []
    for i, kwh in enumerate(uses):
        at = DAY + timedelta(days=start + i)
        end = at + timedelta(hours=2)
        row = {"machine": key, "name": "Vask", "kind": "washer", "measured": True, "cost": 1}
        times = {"start": at.isoformat(), "end": end.isoformat()}
        book._add({**row, **times, "kwh": kwh, "usual": 1, "shape": [kwh]})
        found.append(book.check(key, end))
    return found


def test_for_stort_forbrug_siges_en_gang() -> None:
    book, key, found = machine([0.8, 0.9, 0.7, 0.8, 0.8, 0.9, 0.8, 0.8, 1.2, 1.2, 1.2])
    assert found[:-1] == [None] * 10 and found[-1]["more"] == 50
    assert run(book, key, [1.3], 11) == [None] and book.machines[key]["odd"]
    run(book, key, [0.8], 12)
    assert book.machines[key]["odd"] is None  # det gik over igen


def test_et_varmt_program_er_ikke_en_fejl() -> None:
    _, _, found = machine([0.8] * 8 + [1.6, 0.8, 1.6, 0.8, 1.6, 1.6, 0.8])
    assert not any(found)
    assert not any(machine([5] * 8 + [40] * 3, "car")[2])  # en bil lader aldrig det samme


def test_det_er_i_orden() -> None:
    book, key, _ = machine([0.8] * 8 + [1.2] * 3)
    book.calm(key, DAY + timedelta(days=11))
    assert book.machines[key]["odd"] is None
    assert not any(run(book, key, [1.2] * 12, 12))


def test_taelleren_bliver_ved() -> None:
    book, key, _ = machine([1] * 5)
    assert book.machines[key]["total"] == {"runs": 5, "hours": 10}
    book.remove_run(book.runs[0]["id"])
    book.save_machine({"id": key, "name": "Ny", "kind": "washer", "meter": "sensor.vask"})
    assert book.machines[key]["total"] == {"runs": 4, "hours": 8}
    data = book.dump()
    assert Book.restore(data).machines[key]["total"]["runs"] == 4
    for name in ("total", "watch", "odd", "calm"):  # fra en ældre udgave
        del data["machines"][key][name]
    old = Book(data).machines[key]
    assert old["total"] == {"runs": 4, "hours": 8} and old["watch"]


async def test_uden_de_andre(hass, entry) -> None:  # noqa: F811
    mate = entry.runtime_data
    assert mate.public()["mates"] == {}
    assert mate.for_today() == [] and mate.best({"hours": 2}) is None  # heller ingen priser


async def test_dagens_overblik_og_billigste_tid(hass, entry) -> None:  # noqa: F811
    mate = entry.runtime_data
    prices(hass)
    mate.book.set_settings({"price": "sensor.elpris"})
    key = mate.book.save_machine({"name": "Vask", "kind": "washer"})
    await mate.changed()
    assert "13:00-16:00" in mates.ask(hass, "today")["wattmate"][0]["text"]
    ask = {"hours": 2, "kwh": 2}
    best = await mates.call(hass, "wattmate", "best", ask)
    assert best["start"].hour == 13 and best["cost"] == 2 and best["now"] == 4  # utc
    early = {**ask, "before": mate.now + timedelta(hours=2)}
    assert (await mates.call(hass, "wattmate", "best", early))["cost"] == 4
    assert await mates.call(hass, "wattmate", "best", {"hours": 90}) is None
    mate.book.plan(key, mate.now + timedelta(hours=2), False, mate.now)
    assert any("when" in r for r in mate.for_today())
    assert [set(r) for r in mate.for_night()] == [{"icon", "text", "note"}]
    assert mate.for_night()[0]["note"][2] == ":"
    counts = {(r["id"], r["unit"]): r["value"] for r in mates.ask(hass, "counts")["wattmate"]}
    assert counts == {(key, "runs"): 0, (key, "hours"): 0}


async def test_fejlen_bliver_til_en_opgave(hass, entry) -> None:  # noqa: F811
    mate, asked = entry.runtime_data, []
    events = async_capture_events(hass, "wattmate_using_more")
    raw = {"name": "Vask", "kind": "washer", "meter": "sensor.vask"}
    key = mate.book.save_machine(raw)
    run(mate.book, key, [0.8] * 8 + [1.2] * 2)
    mate.book._add({**mate.book.runs[-1], "id": "x", "start": "2026-12-20T08:00:00+00:00",
                    "end": "2026-12-20T09:00:00+00:00"})  # fmt: skip
    leave = mates.join(hass, "fixmate", "FixMate", "/fixmate", task=lambda d: asked.append(d) or d)
    await mate._odd(key)
    await mate._odd(key)
    await hass.async_block_till_done()
    assert len(events) == len(asked) == 1 and asked[0]["thing"] == "Vask"
    assert "fixmate" in mate.public()["mates"]
    leave()
    assert mate.public()["mates"] == {}

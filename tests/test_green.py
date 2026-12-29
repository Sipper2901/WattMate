"""Den grønneste tid: Energinets prognose, og hvordan den vejer mod prisen."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from test_integration import entry  # noqa: F401

from custom_components.wattmate import danish
from custom_components.wattmate.book import Book, BookError
from custom_components.wattmate.coordinator import BEST
from custom_components.wattmate.prices import QUARTER, Prices

DAY = datetime(2026, 12, 29, tzinfo=UTC)
HOUR = [0.25] * 4  # 1 kWh på en time


def make(price, co2, **more) -> Prices:
    """Et tal for hver time."""

    def spread(rows):
        return {DAY + QUARTER * i: rows[i // 4] for i in range(len(rows) * 4)}

    return Prices(spread(price), co2=spread(co2), **more)


def start(prices, green):
    best = prices.beside({}, 0, green).best(DAY, HOUR, UTC)
    return best["start"].hour, best["cost"]


def test_billigst_groennest_og_begge_dele() -> None:
    prices = make([1.0, 1.5, 1.1, 1.4], [300, 50, 200, 50])
    assert start(prices, "") == (0, 1.0)
    assert start(prices, "green") == (3, 1.4)  # lige grønne: den billigste af dem
    # 1,00 + 0,60, 1,50 + 0,10, 1,10 + 0,40 og 1,40 + 0,10: den tidligste af de to bedste
    assert start(prices, "mix") == (2, 1.1)
    assert prices.best(DAY, HOUR, UTC)["start"] == DAY  # uden et valg tæller CO₂ ikke


def test_uden_prognose_er_det_den_billigste() -> None:
    assert start(make([2, 1, 3], []), "green") == (1, 1)
    # Kendes den kun for nogle af timerne, vælges der blandt dem
    assert start(make([2, 3, 1], [90, 40]), "green") == (1, 3)
    assert make([1], []).grams(DAY, HOUR) is None


def test_egen_sol_udleder_ikke_noget() -> None:
    sun = {DAY + QUARTER * i: 0.2 for i in range(4)}
    prices = make([1, 1], [100, 100], sun=sun)
    assert prices.grams(DAY, HOUR) == pytest.approx(20)
    assert prices.grams(DAY + timedelta(hours=1), HOUR) == pytest.approx(100)


def test_er_der_noget_at_vente_paa() -> None:
    def varies(green, price, co2):
        return make(price, co2).beside({}, 0, green).varies(DAY, UTC)

    assert varies("", [1, 2], [50, 50]) and not varies("green", [1, 2], [50, 50])
    assert varies("green", [1, 1], [50, 90]) and varies("mix", [1, 1], [50, 90])
    assert varies("green", [1, 2], []) and not varies("mix", [1, 1], [50, 50])


def test_energinets_svar() -> None:
    def row(minute, gram, area="DK1", **more):
        when = f"2026-12-29T17:{minute:02}:00"
        return {"Minutes5UTC": when, "PriceArea": area, "CO2Emission": gram, **more}

    rows = [row(0, 10), row(5, 20), row(10, 30), row(15, 8), row(0, 900, "DK2")]
    bad = [row(20, None), row(20, True), row(20, "9"), row(20, -1), row(20, 1e9), 5, None]
    bad += [row(20, 9) | {"Minutes5UTC": x} for x in (None, 5, "i morgen", "")]
    at = datetime(2026, 12, 29, 17, tzinfo=UTC)
    assert danish.co2({"records": rows + bad}, "DK1") == {at: 20.0, at + QUARTER: 8.0}
    for wrong in (None, [], {}, {"records": None}, {"records": 5}):
        assert danish.co2(wrong, "DK1") == {}


@pytest.mark.parametrize(
    ("lat", "lon", "area"),
    [
        (56.16, 10.2, "DK1"), (55.4, 10.39, "DK1"), (57.27, 11.0, "DK1"), (54.9, 10.75, "DK1"),
        (55.68, 12.57, "DK2"), (55.33, 11.14, "DK2"), (54.77, 11.5, "DK2"), (55.1, 14.7, "DK2"),
        (55.97, 11.28, "DK2"),
    ],
)  # fmt: skip
def test_vest_og_oest_for_storebaelt(lat, lon, area) -> None:
    assert danish.area(lat, lon) == area


def test_valget_bliver_tjekket_og_gemt() -> None:
    book = Book()
    for bad in ("GREEN", None, 5, ["green"]):
        with pytest.raises((BookError, TypeError)):
            book.set_settings({"green": bad})
    book.set_settings({"green": "mix"})
    assert Book.restore(json.loads(json.dumps(book.dump()))).settings["green"] == "mix"


async def test_hele_vejen(hass, entry, aioclient_mock, freezer) -> None:  # noqa: F811
    mate = entry.runtime_data
    hass.config.latitude, hass.config.longitude = 55.68, 12.57
    hass.config.language = "da"
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to(DAY + timedelta(hours=8))
    at = DAY + timedelta(hours=8)
    prices = [
        {"start": (at + timedelta(hours=i)).isoformat(), "price": p}
        for i, p in enumerate([1.0, 2.0, 1.5, 3.0, 2.0])
    ]
    hass.states.async_set("sensor.pris", "1", {"prices": prices, "unit_of_measurement": "DKK/kWh"})
    key = mate.book.save_machine({"name": "Vask", "kind": "washer", "hours": 1, "kwh": 1})
    mate.book.set_settings({"price": "sensor.pris"})
    await mate.changed()
    assert not aioclient_mock.mock_calls  # ingen spørger, før det er valgt
    assert mate.public()["co2"] is None and mate.public()["grid"] == "DK2"

    def answer(area="DK2"):
        return {"records": [
            {"Minutes5UTC": (at + timedelta(minutes=5 * i)).strftime("%Y-%m-%dT%H:%M:%S"),
             "PriceArea": area, "CO2Emission": [200, 150, 100, 20, 150][i // 12]}
            for i in range(60)
        ]}  # fmt: skip

    aioclient_mock.get(danish.GREEN, status=500)
    mate.book.set_settings({"green": "green"})
    await mate.changed()
    # Uden prognosen er det den billigste tid, og så siger skærmen det også
    assert mate.public()["machines"][0]["best"]["cost"] == 1 and mate.say("cheap") == (
        "Nu er det billigst"
    )
    assert set(mate.problems()) == {"green"}
    calls = len(aioclient_mock.mock_calls)
    await mate.fetch()
    assert len(aioclient_mock.mock_calls) == calls  # der bliver ikke spurgt igen med det samme
    aioclient_mock.clear_requests()
    aioclient_mock.get(danish.GREEN, json=answer())
    freezer.tick(timedelta(minutes=26))
    await mate.fetch()
    ask = aioclient_mock.mock_calls[-1][1].query
    assert ask["start"] == "2026-12-29T07:15" and ask["filter"] == '{"PriceArea": ["DK2"]}'
    assert mate.problems() == {}
    data = mate.public()
    assert data["co2"] == 200 and [r["co2"] for r in data["hours"]] == [200, 150, 100, 20, 150]
    best = data["machines"][0]["best"]
    assert best["start"][11:16] == "11:00" and best["co2"] == pytest.approx(20)
    assert data["machines"][0]["co2"] > best["co2"]
    offer = mate.offer(key, "", None, None)
    assert offer["best"]["co2"] == pytest.approx(20) and offer["co2"] == pytest.approx(200, abs=60)
    # De andre apps spørger efter den billigste, og dagens overblik viser begge dele
    assert mate.best({"hours": 1})["cost"] == pytest.approx(1.5)
    rows = {r["id"]: r for r in mate.for_today()}
    assert rows["green"]["text"].startswith("Grønnest strøm") and "CO₂" in rows["green"]["note"]
    assert mate.say("cheap") == "Nu er det grønnest"
    # Flytter man til et andet elnet, bliver de gamle tal ikke brugt
    hass.config.longitude = 10.2
    await mate.fetch()
    assert mate.public()["co2"] is None and mate.public()["grid"] == "DK1"
    hass.config.latitude = 40
    assert mate.grid == ""
    mate.book.settings["price"] = "nordpool:abc:DK1"
    assert mate.grid == "DK1"
    mate.book.settings["price"] = "nordpool:abc:SE4"
    assert mate.grid == ""


def test_ordene_findes_paa_skaermen() -> None:
    text = Path("custom_components/wattmate/frontend/text.js").read_text()
    for name, words in BEST.items():
        row = f'{name or chr(34) * 2}: ["{words[0]}", "{words[1]}"]'
        assert row in text

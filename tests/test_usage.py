"""Brugt strøm, favoritprogram og skøn efter model."""

import zlib
from datetime import UTC, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant_custom_component.common import async_mock_service
from test_appliance import ECO, INTENSIV, Dishwasher, add
from test_integration import ask, entry  # noqa: F401

from custom_components.wattmate import sheet, usage
from custom_components.wattmate.book import PERIODS, Book, estimate

ZONE = ZoneInfo("Europe/Copenhagen")
NOW = datetime(2026, 5, 31, 14, 30, tzinfo=ZONE)
BSH = "https://media3.bsh-group.com/Documents/eudatasheet"


def hours(count, kwh=1.0, now=NOW):
    first = now.replace(minute=0).timestamp()
    return {first - 3600 * i: kwh for i in range(count)}


def test_perioder() -> None:
    begin = {k: datetime.fromtimestamp(v, ZONE) for k, v in usage.starts(NOW).items()}
    assert set(begin) == set(PERIODS)
    assert begin["today"].hour == 0 and begin["today"].day == 31
    assert begin["quarter"].date().isoformat() == "2026-02-28"  # 31. februar findes ikke
    assert begin["half"].date().isoformat() == "2025-11-30"
    assert begin["year"].date().isoformat() == "2025-05-31"


def test_kwh_og_penge() -> None:
    used = hours(100)
    rows = usage.summary(used, dict.fromkeys(used, 2.0), NOW)["periods"]
    assert rows["today"] == {"kwh": 15, "cost": 30, "missing": 0, "full": True}
    assert rows["day"]["kwh"] == pytest.approx(24.5) and rows["day"]["full"]
    assert rows["week"]["kwh"] == 100 and not rows["week"]["full"]
    # Uden pris er der intet beløb, og en del uden pris bliver sagt
    assert usage.total(used, {}, 0)["cost"] is None
    half = usage.total(used, dict.fromkeys(list(used)[:50], 1.0), 0)
    assert half["cost"] == 50 and half["missing"] == 50


def test_regningen() -> None:
    now = datetime(2026, 4, 11, tzinfo=ZONE)  # ti hele dage inde i måneden
    used = {now.timestamp() - 3600 * i: 1.0 for i in range(1, 24 * 90)}
    row = usage.bill(used, dict.fromkeys(used, 2.0), 50, now)
    assert row["month"] == "2026-04" and row["now"]["kwh"] == 240 and row["now"]["cost"] == 480
    assert row["about"] == {"kwh": 720, "cost": 1440, "sum": 1490}
    assert row["last"]["kwh"] == 743 and row["last"]["sum"] == 743 * 2 + 50  # sommertid i marts
    # Målt fra den 6.: begyndelsen af måneden bliver også gættet, og sidste måned er der ikke
    short = {h: k for h, k in used.items() if h >= now.timestamp() - 5 * 86400}
    row = usage.bill(short, dict.fromkeys(short, 2.0), 0, now)
    assert row["now"]["kwh"] == 120 and row["about"]["kwh"] == 720 and row["last"] is None
    # Mangler prisen for noget, tæller det med gennemsnittet
    row = usage.bill(used, {h: 2.0 for h in used if h % 7200 == 0}, 0, now)
    assert row["about"]["cost"] == 1440 and row["now"]["missing"] == 120
    # For lidt at gætte ud fra, ingen priser og ingen tal
    few = {h: k for h, k in used.items() if h >= now.timestamp() - 86400}
    assert usage.bill(few, dict.fromkeys(few, 2.0), 0, now)["about"] is None
    assert usage.bill(used, {}, 0, now)["about"] is None
    assert usage.bill({}, {}, 0, now) is None
    # Solceller: der er næsten intet købt i de få timer, hvor prisen kendes
    sunny = {**used, max(used): 0.0002}
    assert usage.bill(sunny, {max(used): 2.0}, 0, now)["about"] is None


def test_pris_fra_foer_wattmate() -> None:
    slots = {datetime.fromtimestamp(7200 + 900 * i, UTC): 1.0 + i for i in range(4)}
    found = usage.past_prices(
        {3600.0: 3.0}, slots, {0.0: 4.0, 3600.0: 9.0}, {0.0: 2.0, 3600.0: 1.0}
    )
    assert found == {0.0: 2.0, 3600.0: 3.0, 7200.0: 2.5}


async def test_siden_med_forbrug(hass, entry, hass_ws_client) -> None:  # noqa: F811
    ws = await hass_ws_client(hass)
    for name, unit, kind in (
        ("plug_energy", "kWh", "total_increasing"),
        ("plug_power", "W", "measurement"),
        ("temperatur", "°C", "measurement"),
    ):
        hass.states.async_set(
            f"sensor.{name}", "5", {"unit_of_measurement": unit, "state_class": kind}
        )

    async def energy(_hass):
        return ["sensor.net"], [], [{"id": "sensor.ovn", "name": "Ovn"}]

    now = entry.runtime_data.now
    data = {i: hours(48, now=now) for i in ("sensor.net", "sensor.ovn", "sensor.plug_energy")}

    async def read(self, ids, _now):
        return {i: data.get(i, {}) for i in ids}

    with patch.object(usage, "energy_overview", energy), patch.object(usage.Usage, "hours", read):
        found = (await ask(ws, "usage"))["result"]
        assert found["house"]["periods"]["week"]["kwh"] == 48
        assert found["bill"]["fees"] == 0 and found["bill"]["about"] is None
        assert (await ask(ws, "compare"))["error"]["code"] == "deal"
        assert [(m["name"], m["show"]) for m in found["meters"]] == [("Ovn", True)]
        assert {m["id"] for m in found["other"]} == {"sensor.plug_energy", "sensor.plug_power"}
        chosen = {
            "meters": [
                {"id": "sensor.ovn", "name": "Min ovn", "show": False},
                {"id": "sensor.plug_energy", "name": "Køleskab"},
            ],
            "periods_each": ["year", "day", "findes ikke"],
        }
        assert (await ask(ws, "settings", {"settings": chosen}))["success"]
        found = (await ask(ws, "usage"))["result"]
    meters = {m["name"]: m for m in found["meters"]}
    # Slået fra, men tallene er der stadig
    assert not meters["Min ovn"]["show"] and meters["Min ovn"]["periods"]["day"]["kwh"] > 0
    assert meters["Køleskab"]["show"] and found["periods"]["each"] == ["day", "year"]
    bad = {"meters": [{"id": "<b>"}]}
    assert (await ask(ws, "settings", {"settings": bad}))["error"]["code"] == "invalid"


def test_statistik_bliver_husket() -> None:
    assert usage._value({"change": -5.0}) == 0  # en ny tæller har ikke brugt minus
    assert usage._value({"change": None, "mean": 0.5}) == 0.5
    assert usage.add([{1.0: 1, 2.0: 2}, {2.0: 3}]) == {1.0: 1, 2.0: 5}


def machine(**more):
    base = {"kind": "dishwasher", "hours": 3, "kwh": 0.9, "label": 0.0, "sheet": None}
    return {**base, **more}


def test_skoen_efter_model() -> None:
    assert estimate(machine(), ECO) == (3.75, 0.75)
    real = machine(sheet={"kwh": 0.937, "hours": 3.8})
    assert estimate(real, ECO) == (3.8, 0.94)
    assert estimate(machine(), INTENSIV)[1] < estimate(real, INTENSIV)[1]
    assert estimate(machine(sheet=real["sheet"], label=54), ECO)[1] == 0.54  # ens eget gælder
    assert estimate(machine(), "Hurtig 45") == (1, 1.0)
    assert estimate(machine(), "ukendt") == (3, 0.9)


def pdf(model="SN43HI55VS", value="0.937"):
    """Et datablad sat op som BSH's."""

    def text(x, y, words):
        codes = b"".join((ord(c) - 29).to_bytes(2) for c in words)
        codes = codes.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
        return b"BT\n/F1 9 Tf\n1 0 0 1 %d %d Tm\n0.01 Tc\n(%s)Tj\nET\n" % (x, y, codes)

    rows = [
        (70, 700, model), (70, 600, "Index"), (200, 600, "1.121"), (70, 500, "Energi i kWh[/cy-"),
        (200, 480, value), (400, 480, "9.5"), (70, 400, "Varighed"), (200, 400, "3:45"),
    ]  # fmt: skip
    body = zlib.compress(b"".join(text(*r) for r in rows))
    return b"%PDF-1.4\nstream\n" + body + b"\nendstream\n"


def test_databladet() -> None:
    good = {"kwh": 0.937, "hours": 3.75}
    assert sheet.parse(pdf(), "SN43HI55VS", "dishwasher") == good
    assert sheet.parse(pdf("ANDEN12345"), "SN43HI55VS", "dishwasher") is None
    assert sheet.parse(pdf(value="9.370"), "SN43HI55VS", "dishwasher") is None  # ikke troligt
    assert sheet.parse(b"%PDF noget andet", "SN43HI55VS", "dishwasher") is None
    assert sheet.clean("sn43hi55vs/01") == "SN43HI55VS" and sheet.clean("../x") == ""


async def test_model_og_favorit(hass, entry, hass_ws_client, aioclient_mock) -> None:  # noqa: F811
    mate, dish, ws = entry.runtime_data, Dishwasher(hass), await hass_ws_client(hass)
    dr.async_get(hass).async_update_device(
        dish.starter.split(":")[1], manufacturer="Siemens", model="SN43HI55VS"
    )
    aioclient_mock.get(
        f"{BSH}/da-DK/SN43HI55VS.pdf", content=pdf(), headers={"Content-Type": "application/pdf"}
    )
    aioclient_mock.get(f"{BSH}/en-DK/SN43HI55VS.pdf", status=307)
    hass.config.country = "DK"
    await add(hass, mate, ws, starter=dish.starter, program="")
    await hass.async_block_till_done(wait_background_tasks=True)
    (row,) = mate.public()["machines"]
    assert row["control"]["model"] == "SN43HI55VS"
    assert row["sheet"] == {"model": "SN43HI55VS", "kwh": 0.937, "hours": 3.75}
    assert row["guide"][ECO]["kwh"] == 0.94
    calls = len(aioclient_mock.mock_calls)
    await mate._minute(mate.now)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(aioclient_mock.mock_calls) == calls  # bladet hentes kun én gang

    assert (await ask(ws, "favourite", {"id": row["id"], "program": INTENSIV}))["success"]
    (row,) = mate.public()["machines"]
    assert row["program"] == INTENSIV and row["quick"]["kwh"] == row["guide"][INTENSIV]["kwh"]
    rows = (await ask(ws, "programs", {"id": row["id"]}))["result"]["programs"]
    assert {r["program"] for r in rows} == {ECO, INTENSIV} and all(r["best"] for r in rows)
    await ask(ws, "run", {"id": row["id"]})
    assert any(c[1].get("program") == INTENSIV for c in dish.calls)  # favoritten bliver brugt


def test_maaned_for_maaned() -> None:
    now = datetime(2026, 4, 11, tzinfo=ZONE)
    used = {now.timestamp() - 3600 * i: 1.0 for i in range(1, 24 * 90)}
    rows = usage.months(used, dict.fromkeys(used, 2.0), 50, now)
    assert [r["month"] for r in rows] == ["2026-02", "2026-03"]  # januar er ikke hel
    assert rows[0] == {"month": "2026-02", "kwh": 672, "cost": 672 * 2 + 50}
    # Kendes prisen kun for halvdelen, er der ingen penge på
    half = usage.months(used, {h: 2.0 for h in used if h % 7200 == 0}, 50, now)
    assert half[0]["cost"] is None and half[0]["kwh"] == 672
    assert usage.months({}, {}, 0, now) == []
    year = {now.timestamp() - 3600 * i: 1.0 for i in range(1, 24 * 500)}
    assert [r["month"] for r in usage.months(year, {}, 0, now)][0::11] == ["2025-04", "2026-03"]


def test_for_hoej_regning() -> None:
    book = Book()
    row = {"month": "2026-12", "fees": 50, "now": {"cost": 300}, "about": {"sum": 900}}
    assert book.too_much(row) is None  # ingen grænse
    book.set_settings({"budget": "800"})
    assert book.too_much(None) is None
    assert book.too_much({**row, "about": None}) is None
    assert book.too_much(row) == ("about", 900) and book.too_much(row) is None
    assert Book(book.dump()).too_much(row) is None  # heller ikke efter en genstart
    spent = {**row, "now": {"cost": 760}}
    assert book.too_much(spent) == ("over", 810) and book.too_much(spent) is None
    assert book.too_much(row) is None  # skønnet bliver ikke sagt bagefter
    assert book.too_much({**row, "month": "2027-01"}) == ("about", 900)
    book.set_settings({"budget": 850})
    assert book.too_much(row) == ("about", 900)


async def test_besked_om_regningen(hass, entry, freezer) -> None:  # noqa: F811
    mate, sent = entry.runtime_data, async_mock_service(hass, "notify", "mobile_app_a")
    row = {"month": "2026-12", "fees": 0, "now": {"cost": 300}, "about": {"sum": 912.5}}
    calls = []

    async def used(_self):
        calls.append(1)
        return {"bill": row, "flows": []}

    async def at(clock):
        freezer.move_to(f"2026-12-{clock}+00:00")
        await mate._bill(mate.now.astimezone(mate.zone))
        await hass.async_block_till_done()

    with patch.object(type(mate), "used", used):
        await at("20T12:00")
        assert not calls
        mate.book.set_settings({"budget": 800, "phones": ["mobile_app_a"]})
        for clock in ("20T05:00", "20T12:01", "20T12:02", "21T12:00", "22T22:00"):
            await at(clock)
    assert len(calls) == 2 and len(sent) == 1
    assert "912" in sent[0].data["message"] and "800" in sent[0].data["message"]


async def test_graense_for_vand_og_varme(hass, entry, freezer) -> None:  # noqa: F811
    mate, sent = entry.runtime_data, async_mock_service(hass, "notify", "mobile_app_a")
    book = mate.book
    row = {"month": "2026-12", "fees": 50, "now": {"cost": 300}, "about": {"sum": 900}}
    flow = {"id": "sensor.vand", "kind": "water", "name": "Vand", "price": 60}
    book.set_settings({"flows": [flow], "phones": ["mobile_app_a"]})
    assert book.too_much(row, "sensor.vand") is None and book.too_much(row, "sensor.x") is None
    del book.settings["flows"][0]["budget"]  # gemt, før der var en grænse
    assert book.too_much(row, "sensor.vand") is None
    book.set_settings({"flows": [{**flow, "budget": "800"}]})
    assert Book.restore(book.dump()).settings["flows"][0]["budget"] == 800
    freezer.move_to("2026-12-20T12:00+00:00")

    async def used(_self):
        shown = {**book.settings["flows"][0], "bill": row}
        return {"bill": None, "flows": [shown, {**shown, "id": "sensor.y", "bill": None}]}

    with patch.object(type(mate), "used", used):
        await mate._bill(mate.now.astimezone(mate.zone))
        await hass.async_block_till_done()
    assert len(sent) == 1 and sent[0].data["title"].startswith("Vand:")
    assert "900" in sent[0].data["message"] and "800" in sent[0].data["message"]
    assert Book(book.dump()).too_much(row, "sensor.vand") is None  # heller ikke efter en genstart
    book.set_settings({"flows": [{**flow, "budget": 850}]})
    assert book.too_much(row, "sensor.vand") == ("about", 900)
    book.set_settings({"flows": []})
    assert book.overs == {}

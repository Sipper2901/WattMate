"""Vandprisen på en adresse. Svarene er dem, tjenesterne giver, skåret ned til det, der bruges."""

import json
from datetime import timedelta

import pytest
from pytest_homeassistant_custom_component.common import async_mock_service
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
from test_integration import entry  # noqa: F401

from custom_components.wattmate import danish, water
from custom_components.wattmate.book import Book, BookError
from custom_components.wattmate.usage import merge_flows

IDENT = "0a3f5089-2a5b-32b8-e044-0003ba298018"
PLACE = {"id": IDENT, "address": "Flakhaven 2, 5000 Odense C", "postcode": 5000}
PRICE = {
    "utility": "VandCenter Syd", "cvr": "17414003", "priceArea": None, "pricePerM3Incl": 20.63,
    "fixedPerYearIncl": 600, "yearAt76m3Incl": 2168, "averagePerM3At76": 28.52,
    "period": "fra 1.1.2026", "stale": False, "next": False,
    "source": "https://www.vandcenter.dk/media/priser2026.pdf", "readOn": "2026-11-27",
}  # fmt: skip
HOUSE = {
    "address": {
        "road": "Flakhaven", "house_number": "2", "postcode": "5000", "city": "Odense",
        "country_code": "dk",
    }
}  # fmt: skip


def reply(data, *, stream=True, **more) -> str:
    text = json.dumps({"result": {"structuredContent": data, **more}, "jsonrpc": "2.0", "id": 1})
    return f"event: message\ndata: {text}\n\n" if stream else text


def report(*rows):
    return {"address": PLACE, "prices": list(rows)}


def test_svarene_bliver_laest() -> None:
    assert water.answer(reply({"a": 1})) == water.answer(reply({"a": 1}, stream=False)) == {"a": 1}
    assert water.answer(reply({"hits": []}, isError=True)) == {}
    for bad in ("", "event: message\n", "<html>", '{"error": {"code": 1}}', "data: [1]\n"):
        with pytest.raises(ValueError):
            water.answer(bad)
    assert water.house(HOUSE) == "Flakhaven 2, 5000 Odense"
    street = {"address": {k: v for k, v in HOUSE["address"].items() if k != "house_number"}}
    assert water.house(street) == "Flakhaven, 5000 Odense"
    for bad in (None, [], {"address": None}, {"address": {**HOUSE["address"], "road": ""}},
                {"address": {**HOUSE["address"], "country_code": "se"}}):  # fmt: skip
        assert water.house(bad) == ""
    assert water.first({"hits": [PLACE], "unambiguous": None}) == IDENT
    assert water.first({"hits": [{"id": "../x"}, 3], "unambiguous": {}}) == ""


def test_prisen() -> None:
    found = water.prices(report({**PRICE, "pricePerM3Incl": 22, "next": True}, PRICE))
    mine = {"name": "VandCenter Syd", "area": "", "price": 20.63, "fee": 600, "stale": False}
    assert found == {"id": IDENT, "address": PLACE["address"], "prices": [mine]}
    two = water.prices(report(PRICE, {**PRICE, "priceArea": "Nord", "fixedPerYearIncl": None}))
    assert [(p["area"], p["fee"]) for p in two["prices"]] == [("", 600), ("Nord", 0)]
    for bad in (None, "x", True, 0, -1, float("nan"), 10**9):
        assert water.prices(report({**PRICE, "pricePerM3Incl": bad}))["prices"] == []
    empty = {"id": "", "address": "", "prices": []}
    for bad in ({}, {"address": 1, "prices": 2}, {"address": {"id": "x"}, "prices": [1, None]}):
        assert water.prices(bad) == empty


def test_prisen_i_bogen() -> None:
    book = Book()
    source = {"id": IDENT, "name": "VandCenter Syd", "area": "", "price": 20.63, "fee": 600}
    row = {"id": "sensor.v", "kind": "water", "price": "20,63", "fee": 600, "drain": "45,5"}

    def saved(**more):
        book.set_settings({"flows": [{**row, "source": source, **more}]})
        return book.settings["flows"][0]

    assert saved()["source"] == source and saved()["drain"] == 45.5
    assert saved(price="21")["source"] is None  # ens egen pris bliver ikke rettet
    assert saved(price="")["source"] is None
    heat = saved(kind="heat")
    assert heat["source"] is None and heat["drain"] is None
    for bad in ({**source, "id": "x"}, {**source, "price": "x"}):
        with pytest.raises(BookError):
            saved(source=bad)
    saved()
    assert Book.restore(book.dump()).settings["flows"] == book.settings["flows"]
    old = {"id": "a", "price": 5.0, "show": True, "night": False, "kind": "water", "name": ""}
    [before] = merge_flows([old], [])  # gemt, før der var spildevand
    assert before["drain"] is None and before["source"] is None


async def test_opslaget(hass, entry, aioclient_mock) -> None:  # noqa: F811
    mate = entry.runtime_data
    hass.config.latitude, hass.config.longitude = 55.39583, 10.38861
    aioclient_mock.get(water.NEAR, json=HOUSE)
    answers = [reply({"hits": [PLACE], "unambiguous": PLACE}), reply(report(PRICE))]

    async def side(method, url, data):
        text = answers[0 if data["params"]["name"] == "find_address" else 1]
        return AiohttpClientMockResponse(method, url, text=text)

    aioclient_mock.post(water.API, side_effect=side)
    found = await mate.water_price("")
    assert found["prices"][0]["price"] == 20.63 and found["id"] == IDENT
    near, first, second = aioclient_mock.mock_calls
    assert dict(near[1].query) == {
        "lat": "55.396", "lon": "10.389", "zoom": "18", "layer": "address", "format": "jsonv2",
    }  # fmt: skip
    asked = {"text": "Flakhaven 2, 5000 Odense"}
    assert first[2]["params"] == {"name": "find_address", "arguments": asked}
    assert second[2]["params"] == {"name": "address_report", "arguments": {"id": IDENT}}
    assert (await mate.water_price(IDENT))["address"] == PLACE["address"]
    assert len(aioclient_mock.mock_calls) == 4
    answers[1] = reply(report())
    with pytest.raises(BookError, match="noprice"):
        await mate.water_price(IDENT)
    answers[1] = "<html>"
    with pytest.raises(BookError, match="net"):
        await mate.water_price(IDENT)
    answers[0] = reply({}, isError=True)
    with pytest.raises(BookError, match="home"):
        await mate.water_price("")
    with pytest.raises(BookError, match="invalid"):
        await mate.water_price("x")
    hass.config.latitude = 40.0
    with pytest.raises(BookError, match="home"):
        await mate.water_price("")
    for status, why in ((429, "busy"), (500, "net")):
        aioclient_mock.clear_requests()
        aioclient_mock.post(water.API, status=status)
        with pytest.raises(BookError, match=why):
            await mate.water_price(IDENT)
    aioclient_mock.clear_requests()
    aioclient_mock.post(water.API, exc=TimeoutError())
    with pytest.raises(BookError, match="net"):
        await mate.water_price(IDENT)


async def test_prisen_bliver_fulgt(hass, entry, aioclient_mock, freezer) -> None:  # noqa: F811
    mate, sent = entry.runtime_data, async_mock_service(hass, "notify", "mobile_app_a")
    hass.config.language, hass.config.currency = "da", "DKK"
    source = {"id": IDENT, "name": "VandCenter Syd", "area": "", "price": 20.63, "fee": 600}
    row = {"id": "sensor.v", "kind": "water", "price": 20.63, "fee": 850, "drain": 40}
    other = {"id": "sensor.egen", "kind": "water", "price": 70}
    mate.book.set_settings(
        {"phones": ["mobile_app_a"], "flows": [{**row, "source": source}, other]}
    )

    def answer(*rows, **more):
        aioclient_mock.clear_requests()
        aioclient_mock.post(water.API, text=reply(report(*rows)), **more)

    async def later(**after):
        freezer.tick(timedelta(**after))
        await mate._follow_water()
        await hass.async_block_till_done()
        return len(aioclient_mock.mock_calls), len(sent)

    answer(PRICE)
    assert await later(minutes=5) == (0, 0)  # ikke lige efter en start
    assert await later(hours=7) == (1, 0)  # kun den, der er slået op, og intet er nyt
    assert await later(days=1) == (1, 0)
    answer({**PRICE, "pricePerM3Incl": 22.5, "fixedPerYearIncl": 640})
    assert await later(days=8) == (1, 1)
    flow, own = mate.book.settings["flows"]
    assert (flow["price"], flow["fee"], flow["drain"]) == (22.5, 890, 40)
    assert flow["source"]["price"] == 22.5 and own["price"] == 70
    text = "VandCenter Syd: 1 m³ koster nu 22,50 kr. (før 20,63 kr.), og det faste beløb er 640,00 kr. om året."  # noqa: E501
    assert sent[0].data["message"] == text
    assert await later(days=8) == (2, 1)
    answer({**PRICE, "utility": "En anden"})  # adressen har fået en anden forsyning
    assert await later(days=8) == (1, 1) and flow["price"] == 22.5
    answer(PRICE, status=500)
    assert await later(days=8) == (1, 1)
    assert await later(hours=26) == (2, 1)  # nede, så der prøves igen dagen efter
    assert danish.UUID.match(flow["source"]["id"])

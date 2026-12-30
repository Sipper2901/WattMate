"""WattMate i Home Assistant."""

import json
from datetime import timedelta
from unittest.mock import patch

import pytest
from homeassistant.core import SupportsResponse, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service
from test_danish import record

from custom_components.wattmate import house
from custom_components.wattmate.const import DOMAIN, EVENT_DONE
from custom_components.wattmate.prices import Prices


@pytest.fixture
async def entry(hass, hass_storage, freezer):
    await hass.config.async_set_time_zone("Europe/Copenhagen")
    freezer.move_to("2026-12-28T11:00:00+00:00")  # kl. 12
    await async_setup_component(hass, "homeassistant", {})
    row = MockConfigEntry(domain=DOMAIN, title="WattMate")
    row.add_to_hass(hass)
    assert await hass.config_entries.async_setup(row.entry_id)
    await hass.async_block_till_done()
    return row


def prices(hass, entity="sensor.elpris"):
    """24 timer fra midnat. Billigst kl. 14-16."""
    start = dt_util.start_of_local_day()
    rows = [
        {"t": (start + timedelta(hours=h)).isoformat(), "p": 1 if h in (14, 15) else 2}
        for h in range(24)
    ]
    hass.states.async_set(entity, "2", {"prices": rows, "unit_of_measurement": "kr/kWh"})


async def ask(client, action, data=None):
    await client.send_json_auto_id({"type": "wattmate/do", "action": action, "data": data or {}})
    while (answer := await client.receive_json())["type"] == "event":
        pass
    return answer


async def test_opsaetning(hass) -> None:
    flow = await hass.config_entries.flow.async_init(DOMAIN, context={"source": "user"})
    done = await hass.config_entries.flow.async_configure(flow["flow_id"], {})
    assert done["type"] == "create_entry"


async def test_fra_pris_til_plan(hass, entry, hass_ws_client, freezer) -> None:
    mate = entry.runtime_data
    prices(hass)
    hass.states.async_set("sensor.andet", "1", {"unit_of_measurement": "kr/kWh"})
    client = await hass_ws_client(hass)
    assert (await ask(client, "sources"))["result"]["sources"] == [
        {"id": "sensor.elpris", "name": "elpris"}
    ]
    settings = {"price": "sensor.elpris", "phones": ["mobile_app_a"]}
    assert (await ask(client, "settings", {"settings": settings}))["success"]
    assert float(hass.states.get("sensor.wattmate_price_now").state) == 2
    assert hass.states.get("sensor.wattmate_price_level").state == "normal"
    hass.states.async_set("switch.vask", "off")
    raw = {"name": "Vask", "hours": 2, "kwh": 2, "starter": "switch.vask"}
    key = (await ask(client, "machine", {"machine": raw}))["result"]["id"]
    best = mate.public()["machines"][0]["best"]
    assert best["start"] == "2026-12-28T13:00:00+00:00" and best["cost"] == 2

    found = await hass.services.async_call(
        DOMAIN, "get_best_time", {"machine": "vask"}, blocking=True, return_response=True
    )
    assert found["start"] == "2026-12-28T14:00:00+01:00" and found["cost_now"] == 4
    found = await hass.services.async_call(
        DOMAIN, "get_best_time", {"hours": 1, "ready": "13:30"}, blocking=True, return_response=True
    )
    assert found["cost"] == 2
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "plan", {"machine": "nej"}, blocking=True)
    data = {"machine": "Vask", "start_it": True}
    await hass.services.async_call(DOMAIN, "plan", data, blocking=True)
    state = hass.states.get("sensor.wattmate_next_planned_start")
    assert state.state == "2026-12-28T13:00:00+00:00" and state.attributes["machine"] == "Vask"

    sent = async_mock_service(hass, "notify", "mobile_app_a")
    turned = async_mock_service(hass, "switch", "turn_on")
    await mate._minute(mate.now)
    assert not turned
    freezer.move_to("2026-12-28T13:00:00+00:00")
    await mate._minute(mate.now)
    await mate._minute(mate.now)
    assert [c.data["entity_id"] for c in turned] == ["switch.vask"] and len(sent) == 1
    assert mate.book.runs[0]["cost"] == 2 and not mate.book.machines[key]["plan"]
    saved = hass.states.get("sensor.wattmate_saved_this_month")
    assert float(saved.state) > 1 and saved.attributes["measured"] == 0


async def test_besked_og_knappen_startet(hass, entry, freezer) -> None:
    mate = entry.runtime_data
    prices(hass)
    mate.book.set_settings({"price": "sensor.elpris", "phones": ["mobile_app_a"]})
    key = mate.book.save_machine({"name": "Vask"})
    await mate.changed()
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    mate.book.plan(key, mate.now, False, mate.now)
    await mate._minute(mate.now)
    press = {"action": sent[0].data["data"]["actions"][0]["action"]}
    for _ in range(2):  # to telefoner svarer på den samme besked
        hass.bus.async_fire("mobile_app_notification_action", press)
        await hass.async_block_till_done()
    assert len(mate.book.runs) == 1
    # Var Home Assistant slukket, starter intet for sent
    mate.book.plan(key, mate.now, False, mate.now)
    freezer.tick(3600)
    await mate._minute(mate.now)
    assert "not started" in sent[-1].data["title"] and "actions" not in sent[-1].data["data"]


async def test_maaler_i_kw(hass, entry, freezer) -> None:
    mate = entry.runtime_data
    prices(hass)
    done, sent = [], async_mock_service(hass, "notify", "mobile_app_a")
    hass.bus.async_listen(EVENT_DONE, callback(lambda e: done.append(e.data)))
    mate.book.set_settings({"price": "sensor.elpris", "phones": ["mobile_app_a"]})
    mate.book.save_machine({"name": "Ovn", "meter": "sensor.ovn", "tell": True, "pause": 5})
    await mate.changed()
    unit = {"unit_of_measurement": "kW"}
    hass.states.async_set("sensor.ovn", "0", unit)
    await hass.async_block_till_done()
    hass.states.async_set("sensor.ovn", "3", unit)
    await hass.async_block_till_done()
    assert mate.book.machines and mate.public()["machines"][0]["run"]
    for i in range(40):
        freezer.tick(60)
        if i == 29:
            hass.states.async_set("sensor.ovn", "unavailable", unit)
            await hass.async_block_till_done()
            hass.states.async_set("sensor.ovn", "0", unit)
            await hass.async_block_till_done()
        await mate._minute(mate.now)
    await hass.async_block_till_done()
    assert len(done) == 1 and done[0]["kwh"] == pytest.approx(1.45, abs=0.06)
    assert len(sent) == 1 and "Ovn" in sent[0].data["title"]
    assert await hass.config_entries.async_reload(entry.entry_id)
    assert entry.runtime_data.book.runs[0]["kwh"] == done[0]["kwh"]


async def test_nord_pool_fra_home_assistant(hass, entry) -> None:
    mate, asked = entry.runtime_data, []

    async def answer(call):
        asked.append(call.data["date"])
        if call.data["date"] == "2026-12-29":
            return {"DK1": []}
        start = dt_util.start_of_local_day()
        return {
            "DK1": [
                {
                    "start": (start + timedelta(minutes=15 * i)).isoformat(),
                    "end": (start + timedelta(minutes=15 * i + 15)).isoformat(),
                    "price": 1000 + i,
                }
                for i in range(96)
            ]
        }

    hass.services.async_register(
        "nordpool", "get_prices_for_date", answer, supports_response=SupportsResponse.ONLY
    )
    mate.book.set_settings({"price": "nordpool:abc:DK1", "vat": 25, "extra": 0.1})
    await mate.changed()
    assert mate.prices.at(mate.now) == pytest.approx(1.048 * 1.25 + 0.1)
    assert asked == ["2026-12-28", "2026-12-29"]
    await mate.fetch()  # spørger ikke igen med det samme
    assert len(asked) == 2


async def test_kun_admin_vaelger_det_der_kan_taendes(
    hass, entry, hass_ws_client, hass_read_only_access_token
) -> None:
    client = await hass_ws_client(hass, hass_read_only_access_token)
    raw = {"machine": {"name": "x", "starter": "switch.x"}}
    assert (await ask(client, "machine", raw))["error"]["code"] == "admin"
    assert (await ask(client, "started", {"id": "nej"}))["error"]["code"] == "gone"
    assert (await ask(client, "plan", {"id": "x", "start": "nej"}))["error"]["code"] == "time"


async def test_morgenbesked(hass, entry) -> None:
    mate = entry.runtime_data
    prices(hass)
    mate.book.set_settings({"price": "sensor.elpris", "phones": ["mobile_app_a"], "morning": 12})
    await mate.changed()
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    await mate._minute(mate.now)
    assert len(sent) == 1 and "13:00-16:00" in sent[0].data["title"]


async def test_backup_ud_og_ind(
    hass, entry, hass_client, hass_ws_client, hass_read_only_access_token
) -> None:
    mate = entry.runtime_data
    key = mate.book.save_machine({"name": "Vask"})
    http, ws = await hass_client(), await hass_ws_client(hass)
    data = await (await http.get("/api/wattmate/backup")).read()
    mate.book.remove_machine(key)
    other = mate.book.save_machine({"name": "Ovn"})
    assert (await ask(ws, "import", {"how": "add"}))["error"]["code"] == "gone"
    found = await (await http.post("/api/wattmate/backup", data=data)).json()
    assert found["machines"] == 1 and list(mate.book.machines) == [other]
    assert (await ask(ws, "import", {"how": "add"}))["success"]
    assert set(mate.book.machines) == {key, other}
    await http.post("/api/wattmate/backup", data=data)
    assert (await ask(ws, "import", {"how": "replace"}))["success"]
    assert list(mate.book.machines) == [key]
    for bad, code in ((b"nej", "backup"), (b"[]", "backup"), (b'{"app":"x"}', "backup")):
        answer = await http.post("/api/wattmate/backup", data=bad)
        assert answer.status == 400 and (await answer.json())["message"] == code
    newer = data.replace(b'"version": 1', b'"version": 9')
    answer = await http.post("/api/wattmate/backup", data=newer)
    assert (await answer.json())["message"] == "newer"
    guest = await hass_client(hass_read_only_access_token)
    assert (await guest.get("/api/wattmate/backup")).status == 401


async def test_dansk_elaftale(hass, entry, hass_ws_client, aioclient_mock, freezer) -> None:
    mate, api = entry.runtime_data, "https://stromligning.dk/api"
    hass.config.latitude, hass.config.longitude = 56.123456, 10.123456
    grid = {"id": "n1_c", "name": "N1 C", "priceArea": "DK1"}
    product = {"id": "v_a", "name": "A", "productType": "variable", "consumptionSurcharge": 0.0312}
    aioclient_mock.get(f"{api}/suppliers", json=[grid])
    aioclient_mock.get(f"{api}/suppliers/find", json=[grid])
    aioclient_mock.get(f"{api}/companies", json=[{"name": "Vind", "products": [product]}])
    ws = await hass_ws_client(hass)
    found = (await ask(ws, "grids"))["result"]
    assert found["found"] == "n1_c" and found["grids"][0]["area"] == "DK1"
    assert dict(aioclient_mock.mock_calls[-1][1].query) == {"lat": "56.123", "long": "10.123"}
    assert (await ask(ws, "firms", {"area": "DK1"}))["result"]["companies"][0]["name"] == "Vind"
    assert (await ask(ws, "firms", {"area": "SE"}))["error"]["code"] == "invalid"
    assert (await ask(ws, "address", {"text": "a"}))["error"]["code"] == "address"

    deal = {"supplier": "n1_c", "supplier_name": "N1 C", "product": "v_a", "name": "Vind - A"}
    aioclient_mock.get(f"{api}/prices", status=500)
    assert (await ask(ws, "deal", {"deal": deal}))["error"]["code"] == "net"
    assert mate.book.settings["price"] == "" and mate.book.settings["deal"] is None

    def answer(days):
        start = dt_util.start_of_local_day()
        times = [start + timedelta(minutes=15 * i) for i in range(96 * days)]
        return {"prices": [record(dt_util.as_utc(t).isoformat()) for t in times]}

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{api}/prices", json=answer(1))
    assert (await ask(ws, "deal", {"deal": deal}))["success"]
    ask_for = aioclient_mock.mock_calls[-1][1].query
    assert ask_for["productId"] == "v_a" and ask_for["from"] == "2026-12-27T23:00:00.000Z"
    assert mate.prices.at(mate.now) == pytest.approx(0.531695)
    hour = mate.public()["hours"][0]
    assert sum(hour["parts"].values()) == pytest.approx(hour["price"], abs=0.001)
    calls = len(aioclient_mock.mock_calls)
    await mate._minute(mate.now)
    assert len(aioclient_mock.mock_calls) == calls  # spørger ikke, før der er noget nyt

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{api}/prices", json=answer(2))
    freezer.move_to("2026-12-28T12:30:00+00:00")
    await mate._minute(mate.now)
    assert mate.prices.end > mate.now + timedelta(hours=30)

    # Ikke på listen: eget tillæg lægges til. En fast pris sendes uden moms
    mate.book.set_settings({"vat": 25, "extra": 9})  # til en sensor. Det må ikke komme oven i
    aioclient_mock.get(f"{api}/suppliers", json=[grid])
    found = (await ask(ws, "compare"))["result"]  # intet målt forbrug, så et almindeligt hus
    assert found["guess"] and found["kwh"] == 333 and found["best"] == []
    assert found["mine"]["cost"] == 13  # 333 kWh med 3,9 øre
    assert (await ask(ws, "usage"))["result"]["bill"] is None
    other = {"deal": {**deal, "product": "", "extra": "0,1"}}
    assert (await ask(ws, "deal", other))["success"]
    assert mate.prices.at(mate.now) == pytest.approx(0.631695)
    assert mate.public()["hours"][0]["parts"]["supplier"] == pytest.approx(0.139)
    assert (await ask(ws, "deal", {"deal": {**deal, "own": "1,25"}}))["success"]
    assert aioclient_mock.mock_calls[-1][1].query["electricityPrice"] == "1.0"
    assert (await ask(ws, "sources"))["result"]["sources"][0]["name"] == "Vind - A"


async def test_morgenbesked_midt_i_et_minut(hass, entry, freezer) -> None:
    """Kvarteret, der lige er begyndt, er med, og i morgen er ikke."""
    mate = entry.runtime_data
    start = dt_util.start_of_local_day()
    rows = [
        {"t": (start + timedelta(hours=h)).isoformat(), "p": 1 if h < 15 else 9 if h == 24 else 2}
        for h in range(30)
    ]
    hass.states.async_set("sensor.elpris", "2", {"prices": rows, "unit_of_measurement": "kr/kWh"})
    mate.book.set_settings({"price": "sensor.elpris", "phones": ["mobile_app_a"], "morning": 12})
    await mate.changed()
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    freezer.move_to("2026-12-28T11:00:07.5+00:00")
    await mate._minute(mate.now)
    assert "12:00-15:00" in sent[0].data["title"] and "9," not in sent[0].data["message"]


async def test_taelleren_husker_over_en_genstart(hass, entry) -> None:
    mate = entry.runtime_data
    key = mate.book.save_machine({"name": "Vask", "meter": "sensor.taeller"})
    mate.book.machines[key]["last"] = {"at": mate.now.isoformat(), "value": 100.0}
    await mate._minute(mate.now)  # måleren er ikke kommet endnu
    assert mate.book.machines[key]["last"]["value"] == 100.0


async def test_tom_maskine_og_en_der_forsvinder(hass, entry) -> None:
    mate = entry.runtime_data
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "plan", {"machine": ""}, blocking=True)
    await mate._due("væk", False, False)
    run = {"name": "Vask", "start": "", "end": "", "kwh": 1, "cost": None}
    await mate._finished("væk", run)


def deal_day(day, days, **new):
    """Priser fra midnat. Fra anden dag gælder de nye beløb."""
    start = dt_util.start_of_local_day(day)
    rows = []
    for i in range(96 * days):
        at = start + timedelta(minutes=15 * i)
        row = record(dt_util.as_utc(at).isoformat())
        if i >= 96 and "grid" in new:
            row["details"]["distribution"] = {"total": new["grid"]}
        rows.append(row)
    return {"prices": rows}


async def test_aftalen_foelger_selv_med(hass, entry, aioclient_mock, freezer) -> None:
    """Nye tariffer, nyt abonnement og en lukket aftale bliver opdaget og sagt én gang."""
    mate, api = entry.runtime_data, "https://stromligning.dk/api"
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    mate.book.set_settings({"phones": ["mobile_app_a"]})
    grid = {"id": "n1_c", "name": "N1 C", "priceArea": "DK1"}
    product = {"id": "v_a", "name": "A", "productType": "variable", "subscriptionMonthly": 20}

    def serve(prices, products):
        aioclient_mock.clear_requests()
        aioclient_mock.get(f"{api}/prices", json=prices)
        aioclient_mock.get(f"{api}/suppliers", json=[grid])
        aioclient_mock.get(f"{api}/companies", json=[{"name": "Vind", "products": products}])

    today = dt_util.now().date()
    serve(deal_day(today, 1), [product])
    deal = {"supplier": "n1_c", "supplier_name": "N1 C", "product": "v_a", "name": "Vind - A",
            "monthly": 25}  # fmt: skip
    await mate.use_deal({"deal": deal})
    assert mate.public()["change"] is None and not sent

    # Morgendagens priser kommer med en ny nettarif
    serve(deal_day(today, 2, grid=0.2), [product])
    freezer.move_to("2026-12-28T12:30:00+00:00")
    await mate._minute(mate.now)
    assert mate.public()["change"] == {
        "day": "2026-12-29", "parts": {"grid": (0.1098, 0.2)},
    }  # fmt: skip
    assert "29/12" in sent[0].data["title"] and "0,200" in sent[0].data["message"].replace(".", ",")
    mate._again = None
    await mate._minute(mate.now)
    assert len(sent) == 1

    # Næste dag er abonnementet steget. Priserne bliver, selv om aftalen er rettet
    serve(deal_day(today, 2, grid=0.2), [{**product, "subscriptionMonthly": 28}])
    freezer.move_to("2026-12-29T12:00:00+00:00")
    await mate._minute(mate.now)
    assert mate.book.settings["deal"]["monthly"] == 35 and len(sent) == 2
    mate.read_prices()
    assert mate.prices.at(mate.now) is not None

    # Aftalen er væk. Ét hul i listen er ikke nok
    other = [{**product, "id": "v_b"}]
    serve(deal_day(today, 2, grid=0.2), other)
    freezer.move_to("2026-12-30T14:00:00+00:00")
    await mate._check_deal()
    assert not mate.public()["gone"] and len(sent) == 2
    freezer.move_to("2026-12-30T16:30:00+00:00")
    await mate._check_deal()
    assert mate.public()["gone"] and len(sent) == 3
    freezer.move_to("2026-12-31T17:00:00+00:00")
    await mate._check_deal()
    assert len(sent) == 3
    serve(deal_day(today, 2, grid=0.2), [product])
    freezer.move_to("2027-01-01T18:30:00+00:00")
    await mate._check_deal()
    assert not mate.public()["gone"]


async def test_siger_til_naar_priserne_mangler(hass, entry, freezer) -> None:
    mate = entry.runtime_data
    sent = async_mock_service(hass, "notify", "mobile_app_a")
    mate.book.set_settings({"price": "sensor.vaek", "phones": ["mobile_app_a"]})
    for clock, told in (("11:00", 0), ("16:59", 0), ("17:00", 1), ("18:00", 1)):
        freezer.move_to(f"2026-12-28T{clock}:00+00:00")
        await mate._minute(mate.now)
        assert len(sent) == told, clock


async def test_et_umuligt_tidspunkt(hass, entry, hass_ws_client) -> None:
    answer = await ask(await hass_ws_client(hass), "run", {"id": "x", "start": "0001-01-01"})
    assert answer["error"]["code"] == "time"


async def test_et_navn_der_er_et_tal(hass, entry) -> None:
    """Et script kan give en enhed et tal som navn. Det må ikke vælte listerne."""
    for name in (2, "Hus"):
        more = {"friendly_name": name, "unit_of_measurement": "W", "device_class": "power"}
        hass.states.async_set(f"sensor.watt_{name}".lower(), "5", more)
    assert [r["name"] for r in house.meters(hass)] == ["2", "Hus"]


async def test_med_i_den_samlede_backup(hass, entry, tmp_path) -> None:
    """Gennem ✨-menuen: lav filen, ødelæg alt, og hent det ind igen."""
    hass.config.language = "da"
    mate, menu = entry.runtime_data, hass.data["mates_hub"]
    key = mate.book.save_machine({"name": "Vask"})
    before = json.loads(json.dumps(mate.book.dump()))
    assert (await menu.backup())["apps"] == ["WattMate"]
    mate.book.remove_machine(key)
    mate.book.save_machine({"name": "Ovn"})
    mate.book.paused = True  # rejsen er begyndt siden
    seen = await menu.look(menu.made[0])
    assert seen["apps"][0]["state"] == "ok" and "1 maskiner" in seen["apps"][0]["text"]
    assert len(await menu.restore(["wattmate"], True, seen["preview"])) == 2
    assert json.loads(json.dumps(mate.book.dump())) == {**before, "paused": True}


async def test_det_der_er_galt_staar_under_reparationer(hass, entry) -> None:
    mate = entry.runtime_data
    assert mate.problems() == {}
    mate.book.save_machine({"name": "Vask", "meter": "sensor.vask", "starter": "home_connect:abc"})
    mate.book.settings.update(phones=["mobile_app_væk"], price="sensor.pris", deal=None)
    mate.prices, mate.gone = Prices({}), 2
    assert set(mate.problems()) == {"phone:mobile_app_væk", "price", "thing:sensor.vask"}
    mate.book.settings["deal"] = {"name": "", "supplier_name": "N1"}
    assert mate.problems()["deal"] == (0, {"name": "N1"})


async def test_vandet_loeber_hele_natten(hass, entry, freezer) -> None:
    mate, sent = entry.runtime_data, async_mock_service(hass, "notify", "mobile_app_a")
    hass.config.language = "da"
    await hass.config.async_set_time_zone("UTC")
    hass.states.async_set("sensor.vand", "5", {"unit_of_measurement": "L"})
    mate.book.set_settings(
        {"phones": ["mobile_app_a"], "flows": [{"id": "sensor.vand", "kind": "water"}]}
    )
    calls = []

    async def night(usage, settings, now):
        calls.append(now)
        return {"sensor.vand": ("Vandmåler", answer)}

    async def at(clock):
        freezer.move_to(f"2026-12-{clock}+00:00")
        await mate._water(mate.now)
        await hass.async_block_till_done()

    async def big(usage, settings, now):
        return [("sensor.vand", "Vandmåler", "water", 0.9, 0.31)] if now.day == 29 else []

    answer = 61.4
    with (
        patch("custom_components.wattmate.coordinator.running_water", night),
        patch("custom_components.wattmate.coordinator.big_days", big),
    ):
        for clock in ("20T06:09", "20T06:10", "20T06:11", "20T13:00", "21T12:00", "21T09:00"):
            await at(clock)
        assert len(calls) == 2 and len(sent) == 1
        assert "Vandmåler målte ca. 61 liter" in sent[0].data["message"]
        row = next(r for r in mate.for_today() if r["icon"] == "💧")
        assert row["note"] == "61 liter i nat" and mate.public()["leaks"]["sensor.vand"]
        answer = 0.0
        await at("22T07:00")
        assert mate.public()["leaks"] == {}
        answer = 80.0
        await at("23T07:00")
        assert len(sent) == 2
        hass.states.async_remove("sensor.vand")
        answer = 0.0
        await at("24T07:00")
        assert mate.book.leaks == {}
        answer = 90.0
        await at("26T07:00")
        answer = None  # Home Assistant var slukket i nat, så det vides ikke
        await at("27T07:00")
        assert mate.book.leaks["sensor.vand"]["litres"] == 90
        mate.book.set_settings({"flows": []})  # måleren er fjernet
        assert mate.book.leaks == {}
        count = len(sent)
        await at("29T07:00")
        text = "Vandmåler: 900 liter i går. Normalt er det 310 liter om dagen."
        assert sent[-1].data["message"] == text and len(sent) == count + 1
        mate._night = None  # Home Assistant blev genstartet
        await at("29T07:05")
        assert len(sent) == count + 1
    with patch("custom_components.wattmate.coordinator.running_water", side_effect=OSError):
        await at("30T07:00")  # statistikken må ikke vælte resten


async def test_en_start_der_fejler_bliver_sagt(hass, entry) -> None:
    """Integrationen bag maskinen kan fejle på sin egen måde. Så må planen ikke dø i stilhed."""

    async def slow(_call):
        raise TimeoutError

    mate, sent = entry.runtime_data, async_mock_service(hass, "notify", "mobile_app_a")
    prices(hass)
    mate.book.set_settings({"price": "sensor.elpris", "phones": ["mobile_app_a"]})
    hass.states.async_set("switch.vask", "off")
    hass.services.async_register("switch", "turn_on", slow)
    key = mate.book.save_machine({"name": "Vask", "starter": "switch.vask"})
    await mate.changed()
    mate.book.plan(key, mate.now, True, mate.now)
    await mate._minute(mate.now)
    assert len(sent) == 1 and "Vask" in sent[0].data["title"]
    assert not mate.book.machines[key]["plan"] and not mate._starting

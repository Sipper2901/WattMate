"""Vandprisen fra ende til anden, som man selv ville. Med SHOTS=mappe gemmes billeder.

Der bliver ikke spurgt på nettet: svaret er det, Vandrapport.dk giver for et rådhus."""

from __future__ import annotations

import os
import re
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

IDENT = "0a3f5089-2a5b-32b8-e044-0003ba298018"
ANSWER = """(prices) => {
  const seek = (root) => root.querySelector("wattmate-panel") || [...root.querySelectorAll("*")]
    .map((x) => x.shadowRoot && seek(x.shadowRoot)).find(Boolean);
  const app = seek(document);
  const real = app.constructor.prototype.do;
  app.do = async function (action, data) {
    if (action === "address") return { addresses: [
      { id: "IDENT", name: "Flakhaven 2, 5000 Odense C" }, { id: null, name: "Flakhaven" }] };
    if (action !== "water_price") return real.call(this, action, data);
    return { id: "IDENT", address: "Flakhaven 2, 5000 Odense C", prices };
  };
}""".replace("IDENT", IDENT)


MONTHS = """([months, bill]) => {
  const seek = (root) => root.querySelector("wattmate-panel") || [...root.querySelectorAll("*")]
    .map((x) => x.shadowRoot && seek(x.shadowRoot)).find(Boolean);
  const app = seek(document);
  const years = { days: 300, now: 3010, before: 3422, cost: -1030.5,
    months: months.slice(-3).map((m) => ({ month: m.month, now: 280, before: 330 })) };
  const row = (name, kwh, cost) => ({ name, kwh, cost });
  const night = { day: "2026-12-30", house: row("", 3.5, 7), rest: row("", 2.8, null),
    rows: [row("TV <b>", 0.7, 1.4)] };
  app.usage = { ...app.usage, months, bill, years, night };
  app.draw();
}"""


FLOW = """([months, bill]) => {
  const seek = (root) => root.querySelector("wattmate-panel") || [...root.querySelectorAll("*")]
    .map((x) => x.shadowRoot && seek(x.shadowRoot)).find(Boolean);
  const app = seek(document), one = app.usage.flows[0];
  const periods = Object.fromEntries(app.usage.periods.each.map((key) => [key,
    { kwh: 0.4, cost: 30, missing: 0, full: true }]));
  app.usage.flows = [{ ...one, from: "2025-01-01T00:00:00Z", periods, months, bill }];
  app.draw();
}"""


HEAT = """([months, bill]) => {
  const seek = (root) => root.querySelector("wattmate-panel") || [...root.querySelectorAll("*")]
    .map((x) => x.shadowRoot && seek(x.shadowRoot)).find(Boolean);
  const app = seek(document), one = app.usage.flows[0];
  const weather = { warm: false, since: "year", days: 28, used: 1120, before: 900, expect: 1000,
    percent: 12, temp: 1.2, temp_before: 3 };
  app.usage.outdoor = "sensor.ude";
  app.usage.thermometers = [{ id: "sensor.ude", name: "Ude", out: true }];
  const heat = { kind: "heat", name: "Fjernvarme", unit: "kWh", weather };
  app.usage.flows = [{ ...one, ...heat, months, bill }];
  app.draw();
}"""


BID = """([deals, bid]) => {
  const seek = (root) => root.querySelector("wattmate-panel") || [...root.querySelectorAll("*")]
    .map((x) => x.shadowRoot && seek(x.shadowRoot)).find(Boolean);
  const app = seek(document), real = app.constructor.prototype.do;
  app.asked = [];
  app.do = async function (action, data) {
    if (action === "bid") app.asked.push(data.bid);
    return action === "compare" ? deals : action === "bid" ? bid : real.call(this, action, data);
  };
  app.open('<button data-act="deals">x</button>');
}"""


async def offer(page: Any, shot: Any) -> None:
    """Et tilbud på en elaftale. Der bliver heller ikke spurgt på nettet her."""
    mine = {"surcharge": 0.1, "monthly": 29, "cost": 64}
    other = {**mine, "firm": "Vind <b>", "name": "A", "cost": 40, "id": "a"}
    deals = {"kwh": 350, "guess": False, "fixed": False, "mine": mine, "near": [], "best": [other]}
    months = [{"month": f"2026-{n}", "kwh": 350, "mine": 700 + n, "offer": 705} for n in (10, 11)]
    bid = {"kwh": 700, "mine": 1421, "offer": 1410, "days": 61, "months": months, "guess": True}
    await page.evaluate(BID, [deals, bid])
    await page.locator("[data-act=deals]").last.click()
    await page.locator("dialog[open] [name=price]").fill("79,5")
    await page.locator("dialog[open] button.go").click()
    await page.locator("#bid", has_text=re.compile(r"11[^0-9].*billigere")).wait_for()
    assert await page.locator("#bid tr").count() == 3
    await shot("tilbud")
    await page.locator("dialog[open] [data-act=close]").last.click()


LIVE = """([rows, states]) => {
  const seek = (root) => root.querySelector("wattmate-panel") || [...root.querySelectorAll("*")]
    .map((x) => x.shadowRoot && seek(x.shadowRoot)).find(Boolean);
  const app = seek(document);
  const set = (more) => Object.entries(more).map(([id, state]) =>
    [id, { entity_id: id, state, attributes: { unit_of_measurement: "W" } }]);
  app.liveData = { rows };
  app.liveAt = Date.now();
  app.hass = { ...app._hass, states: { ...app._hass.states, ...Object.fromEntries(set(states)) } };
  app.draw();
}"""


async def live(page: Any, house: Any, shot: Any) -> None:
    """Hvad enhederne bruger lige nu. Det, der bruger mest, står øverst, og tallene skifter."""
    await page.locator("[data-act=tab][data-id=live]").click()
    await page.locator("main .live, main .empty p").first.wait_for()
    names = {"sensor.t_tv": "TV", "sensor.t_ovn": "Ovn <b>", "sensor.t_lampe": "Lampe"}
    rows = [{"id": k, "name": n, "room": "Stue", "show": True} for k, n in names.items()]
    await page.evaluate(LIVE, [rows, {"sensor.t_tv": "85.5", "sensor.t_ovn": "2100"}])
    first = page.locator(".live [data-id='sensor.t_ovn']")
    await first.get_by_text("2.100 W").wait_for()
    assert await first.evaluate("el => el.style.order") == "0"
    assert await page.locator(".live [data-id]:visible").count() == 2
    await page.locator("[data-act=live-off]").click()
    assert await page.locator(".live [data-id]:visible").count() == 3
    await shot("live")
    await page.locator("[data-act=live-choose]").click()
    await page.locator("dialog[open] [name=show]").nth(2).uncheck()
    await page.locator("dialog[open] button.go").click()
    await page.locator("dialog[open]").wait_for(state="hidden")
    ask = {"type": "wattmate/do", "action": "settings", "data": {"settings": {"live": []}}}
    await house.ask(ask)
    await page.locator("[data-act=tab][data-id=usage]").click()


async def car(page: Any, house: Any, base: str, shot: Any) -> None:
    """Elbilens ladeplan, næste tur, og hvad et bad koster."""
    top = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    rows = [
        {"t": (top + timedelta(hours=h)).isoformat(), "p": 1 + (h * 7) % 5 / 2} for h in range(40)
    ]
    pris = {"prices": rows, "unit_of_measurement": "kr/kWh", "friendly_name": "Elpris"}
    level = {"unit_of_measurement": "%", "device_class": "battery"}
    await house.post("/api/states/sensor.elpris", json={"state": "1", "attributes": pris})
    await house.post("/api/states/sensor.bil", json={"state": "40", "attributes": level})
    await house.post("/api/states/switch.lader", json={"state": "off"})
    order = {"type": "wattmate/do", "action": "settings"}
    await house.ask({**order, "data": {"settings": {"price": "sensor.elpris", "hot": ""}}})
    await page.goto(f"{base}/wattmate", timeout=90000)
    await page.locator("[data-act=new-machine]").first.click(timeout=60000)
    await page.locator("[name=name]").fill("Bilen <b>")
    await page.locator("[name=kind]").select_option("car")
    await page.locator("[name=battery]").select_option("sensor.bil")
    await page.locator("[name=size]").fill("60")
    await page.locator("[name=power]").fill("11")
    await page.locator("[name=target]").fill("80")
    assert not await page.locator("#smart").is_visible()
    await page.locator("details", has=page.locator("[name=starter]")).locator("summary").click()
    await page.locator("[name=starter]").select_option("switch.lader")
    await page.locator("[name=smart]").check()
    for day in range(7):
        await page.locator(f"[name=day_{day}]").fill("07:00")
    await page.locator("#smart").scroll_into_view_if_needed()
    await shot("watt-bil-uge")
    await page.locator("dialog[open] button.go").click()
    await page.locator("dialog[open]").wait_for(state="hidden")
    trip = page.locator("[data-act=tour]")
    await trip.click()
    # Før kl. 7 ligger næste planlagte afgang stadig i dag.
    now = datetime.now(ZoneInfo("Europe/Copenhagen"))
    departure = now.date() + timedelta(days=int(now.hour >= 7))
    await page.locator("[name=day]").select_option(departure.isoformat())
    await page.locator("[name=at]").fill("09:30")
    await page.locator("[name=target]").fill("100")
    await shot("watt-bil-tur")
    await page.locator("dialog[open] button.go").click()
    await page.locator("dialog[open]").wait_for(state="hidden")
    await page.get_by_text("40 % nu, lades til 100 %").wait_for()
    await trip.scroll_into_view_if_needed()
    await shot("watt-bil")
    await trip.click()
    await page.locator("[data-act=tour-off]").click()
    await page.get_by_text("40 % nu, lades til 80 %").wait_for()

    await page.locator("[data-act=cost]").click()
    await page.locator(".price").first.wait_for()
    more = page.locator("[data-act=cost-step][data-id=shower][data-n='1']")
    await more.click()
    await more.click()
    await page.get_by_text("10 min", exact=True).wait_for()
    await shot("watt-pris")
    await page.locator("[data-act=cost-add]").click()
    await page.locator("[name=name]").fill("Spabad <b>")
    await page.locator("[name=k_watts]").fill("2000")
    await page.locator("[name=k_minutes]").fill("90")
    await page.locator("dialog[open] button.go").click()
    await page.get_by_text("Spabad <b>").wait_for()
    await page.locator("[data-act=cost-setup]").click()
    await page.locator("[name=hot]").select_option("heat")
    await page.locator("[name=hot_price]").fill("0,85")
    await shot("watt-varmt")
    await page.locator("dialog[open] button.go").click()
    await page.locator("[data-act=cost-drop]").scroll_into_view_if_needed()
    assert not await page.locator(".price").get_by_text("Uden at varme vandet.").count()
    await shot("watt-pris-egne")
    drop = page.locator("[data-act=cost-drop]")
    await drop.click()
    await drop.click()
    await drop.wait_for(state="detached")
    await page.locator("dialog[open] [data-act=close]").last.click()


async def run(page: Any, house: Any, base: str) -> None:
    async def shot(name: str) -> None:
        if folder := os.environ.get("SHOTS"):
            await page.wait_for_timeout(400)
            await page.screenshot(path=f"{folder}/{name}.png")

    async def saved() -> dict[str, Any]:
        ask = {"type": "wattmate/do", "action": "usage", "data": {}}
        return (await house.ask(ask))["flows"][0]

    # Måned for måned, og grænsen for regningen. Tallene er givet, for der er intet målt her
    limit = {"type": "wattmate/do", "action": "settings"}
    months = [
        {"month": f"2025-{m:02}", "kwh": 300 + 9 * m, "cost": 600 + 40 * m} for m in range(2, 13)
    ]
    now = {"month": "2026-01", "fees": 90, "now": {"kwh": 90, "cost": 210, "missing": 0},
           "about": {"kwh": 430, "cost": 1110, "sum": 1200}, "last": None}  # fmt: skip
    await house.ask({**limit, "data": {"settings": {"budget": 900}}})
    await page.goto(f"{base}/wattmate", timeout=90000)
    await page.locator("[data-act=tab][data-id=usage]").click(timeout=60000)
    await page.locator("[data-act=usage-choose]").wait_for()
    await page.evaluate(MONTHS, [months, now])
    await page.locator(".months .about").wait_for()
    assert await page.locator(".months > div").count() == 12
    await page.get_by_text("Over jeres grænse på 900").wait_for()
    await page.locator(".months").scroll_into_view_if_needed()
    await shot("maaneder")
    await page.get_by_text("Du har brugt 412 kWh mindre.").scroll_into_view_if_needed()
    await shot("to-aar")
    await page.get_by_text("TV <b>").scroll_into_view_if_needed()
    await shot("nat")
    await house.ask({**limit, "data": {"settings": {"budget": 0}}})

    flow = {"id": "sensor.vandmaaler", "kind": "water", "name": "Vandmåler"}
    data = {"settings": {"flows": [flow]}}
    await house.ask({"type": "wattmate/do", "action": "settings", "data": data})
    await page.goto(f"{base}/wattmate", timeout=90000)
    await page.locator("[data-act=tab][data-id=usage]").click(timeout=60000)
    await page.locator("[data-act=flows]").click()
    one = {"name": "VandCenter Syd", "area": "", "price": 20.63, "fee": 600, "stale": False}
    await page.evaluate(ANSWER, [one])
    await page.locator("dialog[open] [data-act=water-price]").click()
    await page.locator("[name=f_drain_0]").fill("45,5")
    assert await page.locator("[name=f_fee_0]").input_value() == "600"
    await shot("vandpris")
    await page.locator("dialog[open] button.go").click()
    await page.locator("dialog[open]").wait_for(state="hidden")
    row = await saved()
    assert (row["price"], row["fee"], row["drain"]) == (20.63, 600, 45.5), row
    assert row["source"]["id"] == IDENT, row

    # Vandet måned for måned, og grænsen. Også her er tallene givet
    await page.locator("[data-act=flows]").click()
    await page.locator("[name=f_budget_0]").fill("250")
    await page.locator("dialog[open] button.go").click()
    await page.locator("dialog[open]").wait_for(state="hidden")
    await page.locator("[data-act=flows]").wait_for()
    assert (await saved())["budget"] == 250
    water = [{"month": f"2025-{m:02}", "kwh": 6 + m / 5, "cost": 200 + 8 * m} for m in range(1, 13)]
    bill = {"month": "2026-01", "fees": 50, "now": {"kwh": 3, "cost": 198, "missing": 0},
            "about": {"kwh": 8.1, "cost": 270, "sum": 320}, "last": None}  # fmt: skip
    await page.evaluate(FLOW, [water, bill])
    button = page.locator("[data-act=flow-months]")
    await button.click()
    await page.locator(".eat .months > div").last.wait_for()
    assert await page.locator(".eat .months > div").count() == 13
    await page.get_by_text("Over jeres grænse på 250").wait_for()
    await button.scroll_into_view_if_needed()
    await shot("vandmaaneder")

    # Varmen mod vejret, og valget af måleren ude
    await page.evaluate(HEAT, [water, bill])
    await page.get_by_text("I bruger 12 % mere varme, end vejret kan forklare").wait_for()
    await page.get_by_text("Det har været 1,8 grader koldere end samme tid sidste år.").wait_for()
    await page.locator(".eat .state").last.scroll_into_view_if_needed()
    await shot("varme")
    await page.locator("[data-act=flows]").click()
    assert await page.locator("[name=outdoor]").input_value() == "sensor.ude"
    await page.goto(f"{base}/wattmate", timeout=90000)
    await page.locator("[data-act=tab][data-id=usage]").click(timeout=60000)

    await live(page, house, shot)
    await offer(page, shot)
    await page.goto(f"{base}/wattmate", timeout=90000)
    await page.locator("[data-act=tab][data-id=usage]").click(timeout=60000)

    # En adresse, man skriver, hvor der er to priser at vælge imellem
    await page.locator("[data-act=flows]").click()
    await page.evaluate(ANSWER, [one, {**one, "area": "Nord", "price": 22.5, "stale": True}])
    await page.locator("dialog[open] details summary").click()
    await page.locator("#w_address_0").fill("Flakhaven 2")
    await page.locator("#w_address_0").press("Enter")
    await page.locator("#w_hits_0 button").click()
    await page.locator("[data-act=water-use]").nth(1).click()
    await shot("vandpris-adresse")
    await page.locator("dialog[open] button.go").click()
    await page.locator("dialog[open]").wait_for(state="hidden")
    row = await saved()
    assert row["price"] == 22.5 and row["source"]["area"] == "Nord", row
    # Retter man selv prisen, bliver den ikke fulgt mere
    await page.locator("[data-act=flows]").click()
    await page.locator("[name=f_price_0]").fill("70")
    await page.locator("dialog[open] button.go").click()
    await page.locator("dialog[open]").wait_for(state="hidden")
    row = await saved()
    assert row["price"] == 70 and row["source"] is None, row
    # Er siden forladt, når svaret kommer, må en besked eller et vindue ikke give en fejl
    await page.evaluate("""() => {
        const el = document.createElement("wattmate-card");
        const find = (root) => [...root.querySelectorAll("*")].flatMap((x) =>
            [x, ...(x.shadowRoot ? find(x.shadowRoot) : [])]);
        el._hass = find(document).find((x) => x.localName === "wattmate-panel")._hass;
        el.toast("x"); el.open("<p>x</p>");
    }""")
    await car(page, house, base, shot)

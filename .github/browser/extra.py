"""Vandprisen fra ende til anden, som man selv ville. Med SHOTS=mappe gemmes billeder.

Der bliver ikke spurgt på nettet: svaret er det, Vandrapport.dk giver for et rådhus."""

from __future__ import annotations

import os
from typing import Any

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


async def run(page: Any, house: Any, base: str) -> None:
    async def shot(name: str) -> None:
        if folder := os.environ.get("SHOTS"):
            await page.wait_for_timeout(400)
            await page.screenshot(path=f"{folder}/{name}.png")

    async def saved() -> dict[str, Any]:
        ask = {"type": "wattmate/do", "action": "usage", "data": {}}
        return (await house.ask(ask))["flows"][0]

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

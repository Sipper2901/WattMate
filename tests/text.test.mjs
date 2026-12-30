import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { measure } from "../custom_components/wattmate/frontend/live.js";
import { KINDS, TEXT, say } from "../custom_components/wattmate/frontend/text.js";

const root = new URL("../custom_components/wattmate/", import.meta.url);
const read = (name) => fs.readFileSync(new URL(name, root), "utf8");

test("alle tekster findes på begge sprog og bliver brugt", () => {
  const code = ["wattmate", "price", "usage", "live", "cost", "drive"].map((f) => read(`frontend/${f}.js`)).join("");
  for (const [key, pair] of Object.entries(TEXT)) {
    assert.equal(pair.length, 2, key);
    assert.ok(pair.every(Boolean), key);
    const holes = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
    assert.equal(holes(pair[0]), holes(pair[1]), key);
    if (["cheap", "normal", "dear", "cardTitle", "own", "extra"].includes(key) || /^((p|b)_|v_(colder|milder))/.test(key)) continue; // prisniveau, batteriet og kortets opsætning
    if (!key.startsWith("e_")) assert.ok(code.includes(`"${key}"`), `${key} bruges ikke`);
  }
  for (const [, key] of code.matchAll(/(?:this|app)\.t\("(\w+)"/g)) assert.ok(TEXT[key], key);
  for (const [, key] of code.matchAll(/say\([\w.]+, "(\w+)"/g)) assert.ok(TEXT[key], key);
});
test("slags og typiske tal er de samme som i Python", () => {
  const rows = [...read("book.py").matchAll(/^ {4}"(\w+)": \(([\d., ]+)\),$/gm)].map((m) => [m[1], m[2].split(",").map(Number)]);
  assert.deepEqual(rows, Object.entries(KINDS).map(([k, v]) => [k, v.slice(3)]));
});
test("live: rækkefølge, rest og slukkede enheder", () => {
  const s = (state, unit_of_measurement = "W") => ({ state, attributes: { unit_of_measurement } });
  const rows = ["a", "b", "c", "d"].map((id) => ({ id }));
  const found = measure(rows, { a: s("20"), b: s("1.5", "kW"), c: s("unavailable"), d: s("-3") }, 2000);
  assert.deepEqual(found.all.map((r) => [r.id, r.watts]), [["b", 1500], ["a", 20], ["d", 0], ["c", null]]);
  assert.deepEqual([found.sum, found.on, found.rest, found.top], [1520, 2, 480, 1500]);
  assert.equal(measure(rows, {}, null).rest, null);
  assert.equal(measure([], {}, 5).rest, 5);
  assert.equal(measure(rows, { a: s("20") }, 5).rest, 0); // målerne melder ikke på samme tid
});
test("fejlkoder har en tekst", () => {
  for (const file of ["book.py", "__init__.py", "coordinator.py"]) for (const [, key] of read(file).matchAll(/BookError\("(\w+)"\)/g)) assert.ok(TEXT[`e_${key}`], key);
});
test("prisens dele har en tekst", () => {
  for (const key of read("danish.py").match(/PARTS = \(([^)]*)\)/)[1].match(/\w+/g)) assert.ok(TEXT[`p_${key}`], key);
});
test("tekst med tal i", () => assert.equal(say(0, "sent", { n: "$&2" }), "Sendt til $&2 telefoner"));

test("tal i felter har ingen punktum ved tusinder", () => {
  const code = read("frontend/wattmate.js");
  const plain = new Function("n", "digits = 2", code.match(/ {2}plain\(n, digits = 2\) \{\n([\s\S]*?)\n {2}\}/)[1]);
  assert.equal(plain.call({ _hass: { language: "da" } }, 1250.5), "1250,5");
  for (const line of code.split("\n")) assert.ok(!/(this\.field\([^)]*|\.value = [^;]*)this\.num\(/.test(line), line);
});

test("tekst på en valgt farve kan altid læses", async () => {
  const { on } = await import("../custom_components/wattmate/frontend/look.js");
  const light = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)).reduce((s, v, i) => s + v * [0.2126, 0.7152, 0.0722][i], 0);
  for (let n = 0; n < 4096; n += 7) {
    const color = `#${[...n.toString(16).padStart(3, "0")].map((c) => c + c).join("")}`;
    const [a, b] = [light(color), light(on(color))].sort((x, y) => y - x);
    assert.ok((a + 0.05) / (b + 0.05) >= 4, `${color} ${on(color)}`);
  }
});
test("alle måder at vise prisen på virker, også uden priser og forbrug", async () => {
  const { DESIGNS, priceView } = await import("../custom_components/wattmate/frontend/price.js");
  const hour = (h) => new Date(Date.UTC(2026, 0, 1, h)).toISOString();
  const app = (data) => ({ lang: 0, data: { price: 1.5, level: "dear", now: hour(8), hours: [], machines: [], ...data }, t: (k, v) => say(0, k, v), time: String, clock: String, money: (n) => `${n} kr.`, zone: () => ({ timeZone: "Europe/Copenhagen" }), chart: () => "", watts: () => null, wattText: () => "", costText: () => "" });
  const hours = Array.from({ length: 30 }, (_, i) => ({ start: hour(8 + i), price: i, level: "cheap" }));
  const machines = [{ kind: "washer", name: "<b>", best: { start: hour(12) } }, { kind: "dryer", name: "T", plan: { start: hour(12) } }, { kind: "car", name: "B", best: { start: hour(12) } }];
  for (const [design] of DESIGNS) for (const data of [{}, { price: null, level: null }, { hours, machines }]) {
    const html = priceView(app(data), design);
    assert.ok(!/undefined|NaN|<b>:/.test(html), `${design}: ${html}`);
  }
});
test("nye tariffer og en lukket aftale vises", () => {
  const code = read("frontend/wattmate.js");
  const news = new Function("esc", "return function () {" + code.match(/ {2}dealNews\(\) \{\n([\s\S]*?)\n {2}\}\n/)[1] + "}")(String);
  const app = (data) => ({ data, admin: true, _hass: { language: "da" }, num: (n) => String(Math.round(n * 10) / 10), t: (k, v) => say(0, k, v) });
  assert.equal(news.call(app({ gone: false, change: null })), "");
  assert.equal(news.call(app({})), "");
  const html = news.call(app({ gone: true, change: { day: "2027-01-01", parts: { state: [0.14375, 0.13125], grid: [0.1, 0.2] } } }));
  assert.match(html, /1\. januar/);
  assert.match(html, /🔻 Energinet: 14\.4 → 13\.1 øre/);
  assert.match(html, /🔺 Netselskab: 10 → 20 øre/);
  assert.match(html, /data-act="deal"/);
  assert.ok(!/undefined|\{/.test(html), html);
});

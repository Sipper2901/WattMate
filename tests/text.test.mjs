import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { KINDS, TEXT, say } from "../custom_components/wattmate/frontend/text.js";

const root = new URL("../custom_components/wattmate/", import.meta.url);
const read = (name) => fs.readFileSync(new URL(name, root), "utf8");

test("alle tekster findes på begge sprog og bliver brugt", () => {
  const code = read("frontend/wattmate.js");
  for (const [key, pair] of Object.entries(TEXT)) {
    assert.equal(pair.length, 2, key);
    assert.ok(pair.every(Boolean), key);
    const holes = (s) => (s.match(/\{\w+\}/g) || []).sort().join();
    assert.equal(holes(pair[0]), holes(pair[1]), key);
    if (["cheap", "normal", "dear", "cardTitle", "own", "extra"].includes(key) || /^p_/.test(key)) continue; // prisniveau og kortets opsætning
    if (!key.startsWith("e_")) assert.ok(code.includes(`"${key}"`), `${key} bruges ikke`);
  }
  for (const [, key] of code.matchAll(/this\.t\("(\w+)"/g)) assert.ok(TEXT[key], key);
  for (const [, key] of code.matchAll(/say\([\w.]+, "(\w+)"/g)) assert.ok(TEXT[key], key);
});
test("slags og typiske tal er de samme som i Python", () => {
  const rows = [...read("book.py").matchAll(/^ {4}"(\w+)": \(([\d., ]+)\),$/gm)].map((m) => [m[1], m[2].split(",").map(Number)]);
  assert.deepEqual(rows, Object.entries(KINDS).map(([k, v]) => [k, v.slice(3)]));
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

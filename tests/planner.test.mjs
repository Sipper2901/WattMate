import test from "node:test";
import assert from "node:assert/strict";
import * as mod from "../custom_components/wattmate/frontend/planner.js";

test("WattMate · planner", () => {
assert.deepEqual(mod.trend([{name:"A",start:"2025-01-15",kwh:3},{name:"A",start:"2025-01-08",kwh:1},{name:"B",start:"2025-01-01",kwh:8}],Date.parse("2025-01-15")),[["A",2]]);
assert.deepEqual(mod.trend([],0),[]);
});

test("WattMate · lokale forslag", () => {
const rows=[1,1,1,1.5].map((kwh,i)=>({name:"Demo",start:"2027-01-0"+(i+1),kwh}));
assert.equal(mod.unusual(rows,Date.parse("2027-01-05")).extra,0.5);
assert.equal(mod.unusual(rows,Date.parse("2027-01-03")),undefined);
assert.equal(mod.unusual(rows,Date.parse("2027-03-05")),undefined);
});

test("Demoen bruger separate eksempler uden forbindelse til hjemmet", () => {
  const one=mod.example(true), two=mod.example(false);
  assert.equal(one.sample,true);
  const h=one._hass||one._h;
  assert.equal(h.callWS,undefined);
  assert.equal(h.connection,undefined);
  assert.notEqual(h.states,(two._hass||two._h).states);
});

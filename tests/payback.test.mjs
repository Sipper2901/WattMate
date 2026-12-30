import test from "node:test";
import assert from "node:assert/strict";
import { payback } from "../custom_components/wattmate/frontend/cost.js";
test("Strømbesparelse med decimalkomma og ingen tilbagebetaling ved uændret forbrug", () => {
  assert.deepEqual(payback([500,200,"2,50",3000]), {annual:750,years:4});
  assert.equal(payback([100,100,2,100]).years,null);
  for (const n of ["", "3,2,3", "-2", "NaN", "Infinity"]) assert.equal(payback([n,10,2,100]),null);
});

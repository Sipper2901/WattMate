import test from "node:test";
import assert from "node:assert/strict";
import * as mod from "../custom_components/wattmate/frontend/planner.js";

test("WattMate · planner", () => {
assert.deepEqual(mod.trend([{name:"A",start:"2025-01-15",kwh:3},{name:"A",start:"2025-01-08",kwh:1},{name:"B",start:"2025-01-01",kwh:8}],Date.parse("2025-01-15")),[["A",2]]);
assert.deepEqual(mod.trend([],0),[]);
});

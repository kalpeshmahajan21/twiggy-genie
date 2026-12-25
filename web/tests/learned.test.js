import assert from "node:assert/strict";
import { test } from "node:test";
import { factLine, forgetPath } from "../app/learned.js";

const FACT = { key: "dish:R043:Butter Chicken", text: "Butter Chicken from Grill Co 43", reason: "You chose it 12 times within 30 days.", saved: false, is_sample: false };

test("every line has the reason", () => {
  assert.equal(factLine(FACT), "Butter Chicken from Grill Co 43. You chose it 12 times within 30 days.");
});

test("a saved usual and sample history are marked", () => {
  assert.equal(factLine({ ...FACT, saved: true, is_sample: true }),
    "Butter Chicken from Grill Co 43. You chose it 12 times within 30 days. (your usual, sample history)");
});

test("the key is safe inside an address", () => {
  assert.equal(forgetPath("food:Pav/Bhaji"), "/api/me/learned/food%3APav%2FBhaji");
});

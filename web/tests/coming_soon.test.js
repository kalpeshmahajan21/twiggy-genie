// The page about what we want to build next. The README says the same.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { PLANS } from "../app/plans.js";

test("there are five plans, and the README has the same ones", () => {
  const readme = readFileSync(new URL("../../README.md", import.meta.url), "utf8");
  assert.equal(PLANS.length, 5);
  for (const [name] of PLANS) assert.ok(readme.includes(`**${name}`), name);
});

test("no other company is named, because we have no permission from them", () => {
  assert.doesNotMatch(JSON.stringify(PLANS), /swiggy|zomato|zepto|blinkit|google|apple|paytm|phonepe/i);
});

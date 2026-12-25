// Run with: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { allergenChoices, readProfile } from "../app/profile.js";

function form(values) {
  const data = new FormData();
  for (const [name, value] of values) data.append(name, value);
  return data;
}

const BASICS = [["diet", "veg"], ["city", "Pune"], ["address", "12 Test Street"]];

test("reads every field, with all ticked allergies", () => {
  const data = form([...BASICS, ["allergens", "dairy"], ["allergens", "peanut"], ["budget", "350"]]);
  assert.deepEqual(readProfile(data), {
    diet: "veg", city: "Pune", address: "12 Test Street", allergens: ["dairy", "peanut"], budget: 350,
  });
});

test("no ticks means no allergies, and an empty budget clears it", () => {
  const profile = readProfile(form([...BASICS, ["budget", ""]]));
  assert.deepEqual(profile.allergens, []);
  assert.equal(profile.budget, null);
});

test("offers the eight allergies we can check", () => {
  assert.deepEqual(Object.keys(allergenChoices([])).sort(),
    ["dairy", "egg", "fish", "gluten", "peanut", "shellfish", "soy", "tree_nut"]);
});

test("a saved allergy we cannot check stays visible, so saving never drops it silently", () => {
  assert.equal(allergenChoices(["peanut", "very_spicy"]).very_spicy, "very spicy (we cannot check this, so every dish is blocked)");
});

test("the comfort food is only in the profile form, and an empty field deletes it", () => {
  assert.equal(readProfile(form([...BASICS, ["comfort_food", " Gulab Jamun "]])).comfort_food, "Gulab Jamun");
  assert.equal(readProfile(form([...BASICS, ["comfort_food", "  "]])).comfort_food, null);
  assert.ok(!("comfort_food" in readProfile(form(BASICS)))); // sign-up does not ask for it
});

test("the wallet limit is a number, and an empty field turns the wallet off", () => {
  assert.equal(readProfile(form([...BASICS, ["wallet_limit", "750"]])).wallet_limit, 750);
  assert.equal(readProfile(form([...BASICS, ["wallet_limit", ""]])).wallet_limit, null);
  assert.ok(!("wallet_limit" in readProfile(form(BASICS)))); // sign-up does not ask for it
});

// Run with: npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { allergenChoices, changedFields, readProfile } from "../app/profile.js";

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

// ---------- The profile page: "Save" appears only when something changed ----------

const SAVED = {
  id: 7, diet: "veg", city: "Pune", address: "12 Test Street", address_line2: null, pincode: "411005", name: "Asha", nickname: null,
  allergens: ["very_spicy", "peanut"], budget: 350, comfort_food: null, wallet_limit: 2000, wallet_balance: 1200, located: false,
};
const shown = (changes = {}) => {
  const now = { diet: "veg", city: "Pune", address: "12 Test Street", address_line2: "", pincode: "411005", name: "Asha", nickname: "", allergens: ["peanut", "very_spicy"], budget: "350", comfort_food: "", wallet_limit: "2000", ...changes };
  return readProfile(form(Object.entries(now).flatMap(([field, value]) => [value].flat().map((one) => [field, one]))));
};

test("nothing changed, also if the allergies come in another order", () => {
  assert.deepEqual(changedFields(SAVED, shown()), {});
});

test("only what changed is sent, so the same wallet limit never fills the wallet again", () => {
  assert.deepEqual(changedFields(SAVED, shown({ nickname: " AJ " })), { nickname: "AJ" });
  assert.deepEqual(changedFields(SAVED, shown({ budget: "", pincode: "" })), { budget: null, pincode: null });
  assert.deepEqual(changedFields(SAVED, shown({ wallet_limit: "" })), { wallet_limit: null });
});

test("a new allergy keeps the saved one that we cannot check", () => {
  assert.deepEqual(changedFields(SAVED, shown({ allergens: ["egg", "peanut", "very_spicy"] })), { allergens: ["egg", "peanut", "very_spicy"] });
  assert.deepEqual(changedFields(SAVED, shown({ allergens: [] })), { allergens: [] });
});

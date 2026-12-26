// The dish that Genie is naming glows
import assert from "node:assert/strict";
import { test } from "node:test";
import { addNamed, dishNow } from "../app/glow.js";
import { speakable } from "../app/voice.js";

const TEXT = "I found 3 dishes: Chilli Paneer, Veg Manchurian and Hakka Noodles, from ₹184. Which one?";
const at = (name, id) => ({ dish_id: id, from: TEXT.indexOf(name), to: TEXT.indexOf(name) + name.length });
const NAMED = [at("Chilli Paneer", "A"), at("Veg Manchurian", "B"), at("Hakka Noodles", "C")];
const when = (word, text = TEXT) => (speakable(text).indexOf(word) + 1) / speakable(text).length; // how much was said when she says this word

test("the glow goes from card to card with her voice and ends with the last name", () => {
  const glow = (word) => dishNow(NAMED, TEXT, when(word));
  assert.deepEqual(["found", "Chilli", "Paneer", "Veg", "and", "Hakka", "from", "Which"].map(glow), [null, "A", "A", "B", "B", "C", null, null]);
});

test("nothing glows when she has finished, was stopped, or named no dish", () => {
  assert.equal(dishNow(NAMED, TEXT, 1), null);
  assert.equal(dishNow([{ dish_id: "A", from: 0, to: TEXT.length }], TEXT, 1), null);
  assert.equal(dishNow([], TEXT, 0.5), null);
});

test("prices are longer when they are spoken, and the glow still fits", () => {
  const text = "I found 9, from ₹1,184 to ₹2,343. Best rated is ₹1,843 from Dosa Point. Cheapest is ₹1,184 from Grill Cafe. Which one?";
  const named = [["Best rated is ₹1,843 from Dosa Point.", "A"], ["Cheapest is ₹1,184 from Grill Cafe.", "B"]].map(([words, id]) => ({ dish_id: id, from: text.indexOf(words), to: text.indexOf(words) + words.length }));
  assert.deepEqual(["to ", "Best", "Point", "Cheapest", "Cafe", "Which"].map((word) => dishNow(named, text, when(word, text))), [null, "A", "A", "B", "B", null]);
});

test("an answer in two parts keeps the letters right", () => {
  const first = "Your order is placed!\n";
  assert.deepEqual(addNamed([], first, undefined), []);
  assert.deepEqual(addNamed([], first, [{ dish_id: "A", from: 1, to: 4 }]), [{ dish_id: "A", from: first.length + 1, to: first.length + 4 }]);
});

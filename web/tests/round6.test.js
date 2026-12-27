import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { cardsOnPage, namedCards } from "../app/glow.js";

const css = readFileSync(new URL("../app/style.css", import.meta.url), "utf8");
const rule = (selector) => css.split("\n").find((line) => line.startsWith(`${selector} {`)) ?? "";

test("the chat slides only when the user opens or closes it, not when the voice is closed", () => {
  assert.doesNotMatch(rule(".panel"), /transition/);
  assert.match(rule(".slides .panel"), /transition: transform/);
  assert.match(rule(".fading .panel .log, .fading .panel .bar, .fading .panel .chat-head, .fading .panel .wake"), /display: none/);
});

test("the cards of all dishes that she names in one answer go first, each once", () => {
  assert.deepEqual(namedCards([{ dish_id: "b" }, { dish_id: "a" }, { dish_id: "b" }]), ["b", "a"]);
});

test("if she names a size that has no card in the short list, the page shows all its dishes", () => {
  const list = { title: "Desserts", kinds: [{ dish_id: "a" }], dishes: [{ dish_id: "a" }, { dish_id: "b" }], named: [] };
  assert.equal(cardsOnPage(list, ["a"]).kinds, list.kinds);
  assert.deepEqual(cardsOnPage(list, ["b"]), { ...list, kinds: undefined, named: ["b"] });
  assert.deepEqual(cardsOnPage(list, ["x"]), list); // it is in no list, so nothing changes
  assert.equal(cardsOnPage(null, ["a"]), null);
});

// The small pieces behind the home page, the photo cards and the voice light.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import test from "node:test";
import { dishesUnder, lastTurn, mentionedDishes } from "../app/answers.js";
import { greeting, titleOf } from "../app/greeting.js";
import { dealLine, rupees } from "../app/money.js";
import { photoOf } from "../app/photos.js";
import { glow, loudnessOf, pieceSizes } from "../app/voice_level.js";

const DISHES = JSON.parse(readFileSync(new URL("../../data/twiggy_genie_v1/dishes.json", import.meta.url), "utf8"));

test("the size in brackets is not part of the photo name", () => {
  assert.equal(photoOf("Rasmalai (Large)"), "/food/rasmalai.webp?v=1");
  assert.equal(photoOf("Rasmalai (Combo) (Coastal)"), "/food/rasmalai.webp?v=1");
  assert.equal(photoOf("Paneer Butter Masala"), "/food/paneer-butter-masala.webp?v=1");
});

test("every dish of the dataset has a photo", () => {
  const names = new Set(DISHES.map((dish) => dish.name));
  assert.ok(names.size > 46);
  const missing = [...names].filter((name) => !existsSync(new URL(`../public${photoOf(name).split("?")[0]}`, import.meta.url)));
  assert.deepEqual(missing, []);
});

test("the greeting uses the name only if we have one", () => {
  assert.deepEqual(greeting("Kalpesh", "dinner"), ["Welcome, Kalpesh.", "What’s for dinner?"]);
  assert.deepEqual(greeting(undefined, "late night"), ["Welcome.", "Late-night hunger?"]);
  for (const meal of ["breakfast", "lunch", "snacks"]) assert.equal(greeting("", meal)[1], `What’s for ${meal}?`);
});

test("a title never says a distance that was not used", () => {
  assert.equal(titleOf("dishes", "Bengaluru", 1), "Top dishes within 1 km");
  assert.equal(titleOf("restaurants", "Bengaluru", 5), "Top restaurants within 5 km");
  assert.equal(titleOf("dishes", "Bengaluru", null), "Top dishes in Bengaluru");
});

const dish = (dish_id, name, restaurant) => ({ dish_id, name, restaurant, price: 100 });
const MYSORE = dish("1", "Mysore Masala Dosa", "Dosa Hub");
const MASALA = dish("2", "Masala Dosa", "Dosa Hub");
const OTHER = dish("3", "Masala Dosa", "Chaat Hub");

test("only dishes that Genie names are shown", () => {
  assert.deepEqual(mentionedDishes([MYSORE, MASALA, OTHER], "Try the Mysore Masala Dosa from Dosa Hub."), [MYSORE]);
  assert.deepEqual(mentionedDishes([MYSORE, MASALA, OTHER], "Masala Dosa from Chaat Hub?"), [OTHER]);
  assert.deepEqual(mentionedDishes([MASALA, OTHER], "Masala Dosa, from which one?"), [MASALA]);
  assert.deepEqual(mentionedDishes([MYSORE], "I found nothing."), []);
  assert.deepEqual(mentionedDishes([MASALA, MASALA], "Masala Dosa"), [MASALA]);
  const twice = dish("4", "Masala Dosa", "Dosa Hub"); // the same name again in one restaurant: the first is the one Genie means
  assert.deepEqual(mentionedDishes([MASALA, twice], "Masala Dosa from Dosa Hub"), [MASALA]);
});

const LINES = [
  { role: "user", text: "dosa" }, { role: "dishes", dishes: [MASALA] }, { role: "assistant", text: "Masala Dosa from Dosa Hub?" },
  { role: "user", text: "yes" }, { role: "tool", name: "preview_order", state: "done" },
  { role: "assistant", text: "Total 100.\nShall I order?" },
];

test("only the newest turn decides how Genie looks", () => {
  assert.deepEqual(lastTurn(LINES), { placed: false, refused: false });
  const placed = [...LINES, { role: "tool", name: "place_order", state: "done" }];
  assert.equal(lastTurn(placed).placed, true);
  assert.equal(lastTurn([...LINES, { role: "tool", name: "place_order", state: "refused" }]).refused, true);
  assert.equal(lastTurn([...placed, { role: "user", text: "thanks" }]).placed, false);
  assert.deepEqual(lastTurn([]), { placed: false, refused: false });
});

test("cards stand under the answer that names the dish, and not under the next one", () => {
  assert.deepEqual(dishesUnder(LINES, 2), [MASALA]);
  assert.deepEqual(dishesUnder(LINES, 5), []);
});

test("money and the other offer are written plainly", () => {
  assert.equal(rupees(1686), "₹1,686");
  const other = { name: "Dosa (Large)", restaurant: "Chaat Hub", total: 80, minutes_later: 5 };
  assert.equal(dealLine(null), "");
  assert.equal(dealLine({ is_best: false, same_size: true, total: 100, other }), "₹20 less at Chaat Hub, 5 min slower");
  assert.equal(dealLine({ is_best: true, same_size: true, total: 70, other }), "Best deal: no other open restaurant has this for less.");
  assert.equal(dealLine({ is_best: false, same_size: false, total: 70, other }), "Another size: Dosa (Large) at Chaat Hub, ₹80");
});

test("the light follows the loudness and stays between 0 and 1", () => {
  assert.equal(loudnessOf([0, 0]), 0);
  assert.equal(loudnessOf([0.5, -0.5]), 0.5);
  assert.ok(glow(0) > 0 && glow(0.05) > glow(0.01) && glow(1) === 1);
  for (const level of [0, 0.5, 1]) assert.ok(pieceSizes(level, 1.3).length === 8 && pieceSizes(level, 1.3).every((size) => size >= 0.5 && size <= 1));
});

test("the photos keep their full strength while Genie thinks", () => {
  const css = readFileSync(new URL("../app/style.css", import.meta.url), "utf8");
  assert.doesNotMatch(css, /^button:disabled \{[^}]*opacity/m);
});

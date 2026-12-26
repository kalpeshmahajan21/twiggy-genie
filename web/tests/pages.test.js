// The pages next to the chat: addresses, the list of dishes, the tracking page, and Genie's walk.
import assert from "node:assert/strict";
import test from "node:test";
import { wordsSaid } from "../app/answers.js";
import { arrange, countLine, tagOf, tagsOf } from "../app/dish_sort.js";
import { pageOf, pathOf } from "../app/pages.js";
import { kmBetween, minutesLeft, placeOn, shareOfWay, stepStates, streets } from "../app/tracking.js";
import { mouthOpen } from "../app/voice_level.js";
import { createWalk } from "../app/walk.js";

const DISHES = [
  { dish_id: "a", price: 286, rating: 4.8, restaurant: "Tadka" }, { dish_id: "b", price: 272, rating: 4.7, restaurant: "Tiffin" },
  { dish_id: "c", price: 228, rating: 3.7, restaurant: "Tadka" }, { dish_id: "d", price: 286, rating: 3.0, restaurant: "Tadka" },
];
const ids = (dishes) => dishes.map((dish) => dish.dish_id).join("");

test("every page has its own address, and an unknown one is the home page", () => {
  for (const page of ["home", "results", "chat", "order", "tracking", "history", "profile"]) assert.equal(pageOf(pathOf(page)), page);
  assert.equal(pathOf("home"), "/");
  assert.equal(pageOf("/order/"), "order");
  assert.equal(pageOf("/nothing"), "home");
});

test("the buttons above the list sort and filter in the browser", () => {
  assert.equal(ids(arrange(DISHES, "top", null)), "abcd");
  assert.equal(ids(arrange(DISHES, "low", null)), "dcba");
  assert.equal(ids(arrange(DISHES, "price", null)), "cbad");
  assert.equal(ids(arrange(DISHES, "top", 280)), "bc");
  assert.equal(countLine(DISHES), "4 dishes from 2 restaurants");
  assert.equal(countLine(DISHES.slice(0, 1)), "1 dish from 1 restaurant");
  assert.equal(tagOf("top", null), "Best rated");
  assert.equal(tagOf("price", null), "Lowest price");
  assert.equal(tagOf("top", 250), "Best rated under ₹250");
});

test("without a button the list keeps Genie's order, and the dishes that she names come first", () => {
  assert.equal(ids(arrange(DISHES, null, null)), "abcd");
  assert.equal(ids(arrange(DISHES, null, null, ["c", "b"])), "cbad");
  assert.equal(ids(arrange(DISHES, null, 280, ["c"])), "cb");
  assert.equal(ids(arrange(DISHES, "top", null, ["c"])), "abcd"); // a button is stronger
});

test("the best rated, the cheapest and the fastest card have a tag", () => {
  const dishes = DISHES.map((dish, i) => ({ ...dish, eta_minutes: 40 - i }));
  assert.deepEqual(tagsOf(dishes), { a: "Best rated", c: "Cheapest", d: "Fastest" });
  assert.deepEqual(tagsOf(dishes.slice(0, 1)), {}); // nothing to compare
  const same = [{ dish_id: "x", rating: 5, price: 90, eta_minutes: 10 }, { dish_id: "y", rating: 4, price: 100, eta_minutes: 20 }];
  assert.deepEqual(tagsOf(same), { x: "Best rated, cheapest and fastest" });
  assert.deepEqual(tagsOf(same.map((dish) => ({ ...dish, eta_minutes: 10 }))), { x: "Best rated and cheapest" }); // every dish is equally fast
});

test("wordsSaid: Genie's words appear while she says them, only whole words", () => {
  const text = "Total ₹572 है। Order कर दूँ?";
  assert.equal(wordsSaid(text, 0), "");
  assert.equal(wordsSaid(text, 1), text);
  const half = wordsSaid(text, 0.5);
  assert.ok(text.startsWith(half) && half.length < text.length && half.length > 5);
  assert.equal(text[half.length], " ");
});

const RESTAURANT = { lat: 18.52, lng: 73.85 };
const HOME = { lat: 18.55, lng: 73.88 };
const between = (share) => ({ lat: RESTAURANT.lat + share * 0.03, lng: RESTAURANT.lng + share * 0.03 });

test("kilometres and share of the way come from the real position of the rider", () => {
  assert.ok(Math.abs(kmBetween(RESTAURANT, HOME) - 4.6) < 0.1);
  assert.equal(shareOfWay({ restaurant: RESTAURANT, home: HOME, rider: RESTAURANT }), 0);
  assert.equal(shareOfWay({ restaurant: RESTAURANT, home: HOME, rider: HOME }), 1);
  assert.ok(Math.abs(shareOfWay({ restaurant: RESTAURANT, home: HOME, rider: between(0.25) }) - 0.25) < 0.01);
  assert.equal(shareOfWay({ restaurant: HOME, home: HOME, rider: HOME }), 1);
});

test("the rider stays on the streets, from the restaurant to the home", () => {
  for (const home of [HOME, { lat: 18.5, lng: 73.8 }, { lat: 18.52, lng: 73.9 }, RESTAURANT]) {
    const road = streets({ restaurant: RESTAURANT, home });
    assert.ok(road.length >= 2);
    for (let i = 1; i < road.length; i++) assert.ok(road[i].x === road[i - 1].x || road[i].y === road[i - 1].y); // a street goes straight
    assert.deepEqual(placeOn(road, 0), road[0]);
    assert.deepEqual(placeOn(road, 1), road.at(-1));
  }
  const north = streets({ restaurant: RESTAURANT, home: HOME });
  assert.ok(north.at(-1).y < north[0].y && north.at(-1).x > north[0].x); // north is up, east is right
});

test("minutes and steps follow the clock", () => {
  const at = (minutes) => new Date(Date.UTC(2026, 11, 26, 14, minutes)).toISOString();
  const steps = [0, 3, 20, 30].map((minutes, i) => ({ name: `step ${i}`, at: at(minutes) }));
  const now = (minutes) => Date.UTC(2026, 11, 26, 14, minutes);
  assert.equal(minutesLeft(steps, now(12)), 18);
  assert.equal(minutesLeft(steps, now(40)), 0);
  assert.deepEqual(stepStates(steps, now(1)), ["now", "", "", ""]);
  assert.deepEqual(stepStates(steps, now(21)), ["done", "done", "now", ""]);
  assert.deepEqual(stepStates(steps, now(31)), ["done", "done", "done", "done"]);
  assert.deepEqual(stepStates(steps, now(-2)), ["now", "", "", ""]); // the clock of this phone is behind our server
  assert.equal(minutesLeft(steps, now(-2)), 30);
});

test("the mouth follows the loudness and is closed in a pause", () => {
  assert.equal(mouthOpen(0), 0);
  assert.equal(mouthOpen(0.01), 0);
  assert.ok(mouthOpen(0.05) > 0 && mouthOpen(0.05) < mouthOpen(0.1));
  assert.equal(mouthOpen(0.9), 1);
});

test("Genie walks, stops, turns at the ends and never leaves the page", () => {
  const walk = createWalk(() => 0.5);
  const seen = [];
  for (let time = 0; time < 120; time += 0.05) seen.push(walk(time, 600));
  assert.ok(seen.every(({ x }) => x >= 0 && x <= 600));
  assert.ok(seen.some(({ step }) => step !== 0) && seen.some(({ step }) => step === 0)); // she also stands still
  assert.ok(seen.some(({ look }) => look > 0) && seen.some(({ look }) => look < 0));
  for (let i = 1; i < seen.length; i++) assert.ok(Math.abs(seen[i].x - seen[i - 1].x) < 4); // slow, no jumps
});

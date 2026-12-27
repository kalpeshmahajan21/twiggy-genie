import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import * as photos from "../app/photos.js";
import { draw } from "./draw.js";
import { createTimes } from "../app/voice_times.js";

const read = (file) => readFileSync(new URL(`../app/${file}`, import.meta.url), "utf8");

// ---------- Part A: photos ----------

// Runs photo.js with a tiny React, so the test decides when a picture is there and when the effects run.
function photoOnPage(dish) {
  const { transformSync } = createRequire(import.meta.url)("next/dist/build/swc");
  const { code } = transformSync(read("photo.js"), { jsc: { parser: { syntax: "ecmascript", jsx: true }, transform: { react: { runtime: "automatic" } } }, module: { type: "commonjs" } });
  const values = [];
  let effects = [];
  let next = 0;
  const react = {
    useState(first) { const i = next++; if (!(i in values)) values[i] = first; return [values[i], (value) => { values[i] = value; }]; },
    useEffect(run, needs) { const i = next++; if (!values[i] || needs.some((one, k) => one !== values[i][k])) effects.push(run); values[i] = needs; },
  };
  const element = (type, props, key) => ({ type, props, key });
  const file = { exports: {} };
  const load = (name) => ({ react, "react/jsx-runtime": { jsx: element, jsxs: element }, "./photos": photos })[name];
  new Function("require", "module", "exports", code)(load, file, file.exports);
  const outer = file.exports.default({ dish });
  const draw = () => { next = 0; return typeof outer.type === "function" ? outer.type(outer.props) : (next = 0, file.exports.default({ dish })); };
  let drawn = draw();
  return {
    key: outer.key,
    pictureLoads() { drawn.props.children.props.onLoad(); },
    effectsRun() { effects.splice(0).forEach((run) => run()); drawn = draw(); },
    get look() { return drawn.props.className; },
  };
}

test("a photo that the browser already has is shown, also when it is there before the first effect", () => {
  for (const time of ["first", "second"]) {
    const photo = photoOnPage("Lemon Rice");
    photo.pictureLoads();
    photo.effectsRun();
    assert.equal(photo.look, "photo ready", time);
  }
});

test("another dish in the same place is a new photo", () => {
  assert.equal(photoOnPage("Lemon Rice").key, "Lemon Rice");
});

// ---------- Part B: one row for each dish ----------

const item = (name, quantity, price) => ({ dish_id: name, name, quantity, unit_price: price, line_total: quantity * price, rating: 4.4 });
const billOf = (...items) => ({ items, restaurant: { name: "Sweet Corner 85", distance_km: null }, eta_minutes: 30, item_total: 500, delivery_fee: 30, tax: 25, total: 555 });

test("two dishes in one order are two rows, each with its photo, name, quantity and price", () => {
  const html = draw("order_page.js", { bill: billOf(item("Rasmalai", 2, 150), item("Fruit Custard", 1, 200)), cart: null, order: null, city: "Pune", yes: "Yes", busy: false });
  const rows = html.split('class="order-row"').slice(1).map((row) => row.split("order-more")[0]);
  assert.equal(rows.length, 2);
  for (const [i, words] of [["rasmalai", "Rasmalai", "2 x", "₹300"], ["fruit-custard", "Fruit Custard", "1 x", "₹200"]].entries()) {
    for (const word of words) assert.ok(rows[i].includes(word), `${word} in row ${i + 1}: ${rows[i].slice(0, 300)}`);
  }
  assert.ok(!html.includes("2 dishes"));
  assert.ok(html.includes("3 plates, about 30 min"));
});

// ---------- Part C: where the time goes ----------

test("the times of one spoken sentence are counted from the last word", () => {
  const shown = [];
  let clock = 1000;
  const times = createTimes({ now: () => clock, show: (line) => shown.push(line) });
  times.mark("end of speech", 1000);
  clock = 2700; times.mark("final text");
  clock = 3900; times.mark("answer text"); times.server({ database: 300, all: 900 });
  clock = 4600; times.mark("first sound"); times.mark("first sound");
  assert.deepEqual(shown, [{ "final text": 1700, "answer text": 2900, "first sound": 3600, server: { database: 300, all: 900 } }]);
  times.mark("first sound"); // she speaks without a question: nothing to count
  assert.equal(shown.length, 1);
});

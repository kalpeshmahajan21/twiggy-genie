import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import * as photos from "../app/photos.js";
import { draw } from "./draw.js";
import { wakeGreeting } from "../app/greeting.js";
import { READY, readyName } from "../app/ready.js";
import { spokenForm } from "../app/spelling.js";
import { createEndOfSpeech, firstSentence } from "../app/voice.js";
import { createLive } from "../app/voice_live.js";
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

// ---------- Part C: faster ----------

const EXAMPLES = JSON.parse(readFileSync(new URL("../../tests/spoken_examples.json", import.meta.url))); // tests/test_round7.py reads the same file

test("the browser asks for the same first words that the server has started", () => {
  for (const [answer, first] of EXAMPLES) assert.equal(firstSentence(spokenForm(answer))[0], first);
});

test("every ready sentence has its sound, and is never cut", () => {
  for (const [name, text] of Object.entries(READY)) {
    assert.ok(existsSync(new URL(`../public/said/${name}.mp3`, import.meta.url)), name);
    assert.deepEqual(firstSentence(text), [text]);
    assert.equal(readyName(text), name);
  }
  assert.deepEqual(firstSentence("Order हो गया! लगभग 34 मिनट में पहुँचेगा।"), ["Order हो गया!", "लगभग 34 मिनट में पहुँचेगा।"]);
  assert.equal(readyName("Total 114 rupees."), undefined);
});

test("what Genie says after her name is always ready, and the screen still shows the name", () => {
  for (const meal of ["breakfast", "lunch", "snacks", "dinner", "late night", undefined]) assert.ok(readyName(wakeGreeting("", meal)));
  assert.equal(wakeGreeting("Asha", "dinner"), "Hi Asha! Dinner में क्या मँगाएँ?");
});

test("a complete sentence ends after 0.7 seconds of silence, every other one after 1.2", () => {
  for (const [complete, expected] of [[true, 1750], [false, 2250]]) {
    const isOver = createEndOfSpeech();
    let ended = null;
    for (let time = 0; time < 4000 && ended === null; time += 50) if (isOver(time > 200 && time <= 1000 ? 0.2 : 0.001, time, complete)) ended = time;
    assert.equal(ended, expected);
  }
});

test("a sentence that goes on after a short pause is not cut", () => {
  const isOver = createEndOfSpeech();
  const loud = (time) => (time > 200 && time <= 1000) || (time > 1600 && time <= 2400); // "masala dosa ... and a lassi"
  for (let time = 0; time <= 3000; time += 50) assert.equal(isOver(loud(time) ? 0.2 : 0.001, time, time < 1600), null);
});

test("the live connection tells if the words are a complete sentence", () => {
  const socket = { send() {}, close() {} };
  const got = [];
  createLive({ open: () => socket, token: "t", onPartial: (...all) => got.push(all) });
  socket.onmessage({ data: '{"type":"partial","text":"something spicy","complete":true}' });
  assert.deepEqual(got, [["something spicy", true]]);
});

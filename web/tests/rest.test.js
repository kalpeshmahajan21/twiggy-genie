// After an order, thanks or bye she switches herself off.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { setup } from "./fake_voice.js";

const read = (file) => readFileSync(new URL(`../app/${file}`, import.meta.url), "utf8");

async function saysLast(t, isLast = true) {
  t.voice.start();
  await t.record({});
  await t.hears("thank you");
  t.voice.speak("Enjoy your meal!", [], isLast);
  await t.spoken();
}

test("15 seconds without a word after the last answer: the voice closes quietly", async () => {
  const t = setup();
  await saysLast(t);
  assert.equal(t.last().state, "listening");
  await t.after(15000);
  assert.deepEqual([t.last().state, t.last().problem, t.log.at(-1)], ["off", "", "mic off"]);
});

test("noise does not make the 15 seconds longer", async () => {
  const t = setup();
  await saysLast(t);
  await t.record({});
  await t.hears("");
  await t.record({}); // she still finds out if this noise had words
  await t.after(15000);
  assert.equal(t.last().state, "thinking");
  await t.hears("");
  assert.deepEqual([t.last().state, t.last().problem], ["off", ""]);
});

test("a word keeps her awake, and then nothing closes", async () => {
  const t = setup();
  await saysLast(t);
  t.word();
  await t.after(15000);
  assert.equal(t.last().state, "listening");
  await t.record({});
  await t.hears("one more dosa");
  assert.deepEqual(t.sent, ["thank you", "one more dosa"]);
  t.voice.speak("Which one?");
  await t.spoken();
  await t.after(15000);
  assert.equal(t.last().state, "listening");
});

test("beside a bill or a question today's time stays", async () => {
  const t = setup();
  await saysLast(t, false);
  await t.after(15000);
  assert.equal(t.last().state, "listening");
});

test("a new talk does not end because of the old 15 seconds", async () => {
  const t = setup();
  await saysLast(t);
  t.voice.stop();
  t.voice.start();
  await t.after(15000);
  assert.equal(t.last().state, "listening");
});

test("the chat tells the voice that this was the last answer", () => {
  assert.match(read("chat.js"), /event\.type === "rest"/);
});

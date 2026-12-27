// Words decide if somebody spoke, not loudness.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createEndOfSpeech } from "../app/voice.js";
import { setup } from "./fake_voice.js";

test("a recording without words is nobody: she listens on, asks nothing and sends nothing", async () => {
  const t = setup();
  t.voice.start();
  for (let i = 0; i < 5; i += 1) {
    await t.record({ noise: i });
    await t.hears("");
    assert.equal(t.last().state, "listening");
  }
  assert.deepEqual(t.sent, []);
  assert.equal(t.log.some((line) => line.startsWith("say")), false);
});

test("noise does not reset the count of silences", async () => {
  const t = setup();
  t.voice.start();
  await t.record(null);
  await t.record(null);
  await t.record({});
  await t.hears("");
  await t.record(null); // the third silence
  assert.equal(t.last().state, "off");
});

test("a whole recording of 20 seconds without a word counts as a silence, so music does not run for ever", async () => {
  const t = setup();
  t.voice.start();
  for (let i = 0; i < 3; i += 1) {
    await t.record({ isFull: true });
    await t.hears("");
  }
  assert.equal(t.last().state, "off");
});

const LOUD = 0.2;
// words: the times of new words. Returns when the recording ended, and why.
function listenWith({ loud, words, until = 21000 }) {
  const isOver = createEndOfSpeech(0.001);
  for (let time = 0; time <= until; time += 50) {
    const wordAt = words.filter((at) => at <= time).at(-1);
    const answer = isOver(loud(time) ? LOUD : 0.001, time, false, wordAt);
    if (answer) return { answer, time };
  }
  return null;
}

test("with noise the sentence is over 1.2 seconds after the last new word", () => {
  const end = listenWith({ loud: () => true, words: [600, 900, 1200, 1500] });
  assert.equal(end.answer, "speech");
  assert.ok(end.time > 2650 && end.time <= 2800, `${end.time}`);
});

test("noise without a word does not end like this", () => {
  assert.equal(listenWith({ loud: () => true, words: [] }).time, 20000);
});

test("a second part after a pause is not cut, although its words come late", () => {
  const loud = (time) => (time >= 200 && time <= 1000) || (time >= 2050 && time <= 3200);
  const end = listenWith({ loud, words: [500, 800, 1100, 2700, 3000, 3300], until: 9000 });
  assert.ok(end.time > 4350, `${end.time}`);
});

test("with a drum that has gaps it ends at the latest 2.4 seconds after the last word", () => {
  const end = listenWith({ loud: (time) => time % 900 < 500, words: [600, 1000] });
  assert.ok(end.time <= 3500, `${end.time}`);
});

// What the screen shows while the user talks with Genie: only the user's own words.
import assert from "node:assert/strict";
import { test } from "node:test";
import { createWalk, liftOver } from "../app/walk.js";
import { labelOf, herWords, myWords, voiceNote } from "../app/voice_words.js";

const LINES = [{ role: "user", text: "old" }, { role: "assistant", text: "Old answer" }];

test("only the user's own words, the newest ones", () => {
  assert.equal(myWords([], ""), "");
  assert.equal(myWords(LINES, "do masala"), "do masala");
  assert.equal(myWords([...LINES, { role: "user", text: "2 masala dosa" }, { role: "assistant", text: "₹572. Order?" }], ""), "2 masala dosa");
});

test("her words are only for the Show text button", () => {
  assert.equal(herWords(LINES), "Old answer");
  assert.equal(herWords([...LINES, { role: "user", text: "yes" }]), ""); // she has not answered yet
  assert.equal(herWords([{ role: "user", text: "hi" }, { role: "error", text: "The connection was lost." }]), "The connection was lost.");
});

test("two notes stay: a problem with the microphone, and how to stop her in backup mode", () => {
  assert.equal(voiceNote({ state: "listening", text: "I can't hear you. Check your microphone." }), "I can't hear you. Check your microphone.");
  assert.equal(voiceNote({ state: "speaking", backup: true, text: "Talk over me, or tap Genie to stop her." }), "Tap Genie to stop her");
  assert.equal(voiceNote({ state: "speaking", backup: false, text: "You can talk over me." }), "");
  assert.equal(voiceNote({ state: "thinking", backup: true, text: "" }), "");
  assert.equal(voiceNote(null), "");
});

function positions(isFree, { mayWalk = true, seconds = 200 } = {}) {
  const walk = createWalk(() => 0.5);
  const seen = [];
  for (let time = 0; time < seconds; time += 0.05) seen.push({ time, ...walk(time, 600, isFree, mayWalk) });
  return seen;
}

test("Genie never stops on a price or a button", () => {
  const isFree = (x) => x > 300 && x < 400;
  const stops = positions(isFree).filter(({ time, step }) => time > 1 && step === 0);
  assert.ok(stops.length > 20);
  assert.ok(stops.every(({ x }) => isFree(x)));
});

test("if there is no free place she keeps walking", () => {
  assert.ok(positions(() => false).filter(({ time, step }) => time > 1 && step === 0).length < 10); // step is also 0 for a moment inside a walk
});

test("if the floor is full of words she stands higher, but only as high as needed", () => {
  assert.equal(liftOver(() => true, 600), 0);
  const names = (x, lift) => lift >= 80; // a row of names, 80 pixels high
  assert.equal(liftOver(names, 600), 80);
  assert.equal(liftOver((x) => x < 100, 600), 0); // no better place higher up
  assert.equal(liftOver((x) => x < 300, 600), 0); // half of the floor is free, so she walks there
  assert.equal(liftOver(() => false, 600), 0);
});

test("while Genie thinks she stands still, but only on a free place", () => {
  const seen = positions((x) => x > 200, { mayWalk: false }).filter(({ time }) => time > 20);
  assert.ok(seen.every(({ x, step }) => x > 200 && step === 0));
});

test("Genie turns back before a price, and hurries away if the page scrolls one under her", () => {
  const walk = createWalk(() => 0.5);
  const isClear = (x) => x < 200 || x > 420; // she would cover a price between 200 and 420
  let covered = 0;
  for (let time = 0; time < 60; time += 0.02) if (!isClear(walk(time, 900, isClear, true, isClear).x)) covered += 0.02;
  assert.ok(covered < 4, `${covered} of 60 seconds`);
  const other = createWalk(() => 0.5);
  let seconds = 0;
  for (let time = 0; time < 10; time += 0.02) other(time, 900);
  for (let time = 10; time < 20; time += 0.02) if (Math.abs(other(time, 900, (x) => Math.abs(x - 330) > 130, true, (x) => Math.abs(x - 330) > 130).x - 330) <= 130) seconds += 0.02;
  assert.ok(seconds < 3, `${seconds} seconds`);
});

test("\"Listening\" is only shown when the microphone runs", () => {
  assert.equal(labelOf("listening", { mic: "asking" }), "Allow the microphone");
  assert.equal(labelOf("listening", { mic: "opening" }), "One moment");
  assert.equal(labelOf("listening", { mic: "open" }), "Listening");
  assert.equal(labelOf("speaking", { mic: "opening" }), "Speaking");
  assert.equal(labelOf("off", null), "");
});

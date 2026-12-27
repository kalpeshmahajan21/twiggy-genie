import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { wakeGreeting } from "../app/greeting.js";
import { createNameSound } from "../app/name_sound.js";
import { createSpeaker } from "../app/voice.js";
import { withHerName } from "../app/wake.js";

const TEXT = wakeGreeting("Kalpesh", "lunch");
const read = (file) => readFileSync(new URL(`../app/${file}`, import.meta.url), "utf8");

test("the greeting with the name is made once and kept", async () => {
  const asked = [];
  const sound = createNameSound(async (text) => { asked.push(text); return new Uint8Array([1, 2]).buffer; });
  assert.equal(sound.isReady(TEXT), false);
  await Promise.all([sound.prepare(TEXT), sound.prepare(TEXT)]);
  await sound.prepare(TEXT);
  assert.deepEqual(asked, ["Hi Kalpesh! Lunch में क्या मँगाएँ?"]);
  assert.equal(sound.isReady(TEXT), true);
  structuredClone(sound.get(TEXT), { transfer: [sound.get(TEXT)] }); // the browser empties the copy that it plays
  assert.equal(sound.get(TEXT).byteLength, 2);
});

test("without a sound with the name, the ready one is used", async () => {
  let resolve;
  const slow = createNameSound(() => new Promise((done) => { resolve = done; }));
  slow.prepare(TEXT);
  assert.equal(slow.toSay("Kalpesh", "lunch"), "Hi! Lunch में क्या मँगाएँ?");
  resolve(new ArrayBuffer(2));
  await new Promise(setImmediate);
  assert.equal(slow.toSay("Kalpesh", "lunch"), TEXT);
  assert.equal(slow.toSay("", "lunch"), "Hi! Lunch में क्या मँगाएँ?");
  const broken = createNameSound(async () => { throw new Error("limit"); });
  await broken.prepare(TEXT);
  assert.equal(broken.toSay("Kalpesh", "lunch"), "Hi! Lunch में क्या मँगाएँ?");
});

test("the greeting with the name plays as one sound", async () => {
  const asked = [];
  const speaker = createSpeaker({
    prepare: async (text) => { asked.push(text); return text; }, play: async () => {}, playBackup: async () => {}, playWaitLine: async () => {}, silence() {}, rest: async () => {},
    isOneSound: (text) => text === TEXT,
  });
  await speaker.say(TEXT);
  assert.deepEqual(asked, [TEXT]);
});

test("the sound is made only while the switch is on and there is a name", () => {
  assert.match(read("chat.js"), /if \(wake\.on && wake\.can && myName && suggested\) nameSound\.prepare\(/);
});

test("the saved sounds are loaded before she is called", () => {
  assert.match(read("chat.js"), /if \(wake\.on && wake\.can\) prepareVoice\(\);/);
});

test("who goes on talking after Hey Genie gets an answer, not a greeting", () => {
  assert.match(read("chat.js"), /startTalking\(text \? \{ heard: text \} : \{ say: /);
});

test("a taught spelling at the end of thanks, bye and small talk is her name", () => {
  const learned = ["hey jaani", "heyjini"];
  assert.equal(withHerName("Thank you, jaani.", learned), "Thank you, Genie");
  assert.equal(withHerName("Okay, thank you heyjini", learned), "Okay, thank you, Genie");
  assert.equal(withHerName("Good night Jaani!", learned), "Good night, Genie");
  assert.equal(withHerName("शुक्रिया jaani", learned), "शुक्रिया, Genie");
  assert.equal(withHerName("I want jaani", learned), "I want jaani");
  assert.equal(withHerName("yes jaani", learned), "yes jaani");
  assert.equal(withHerName("Thank you, one biryani", learned), "Thank you, one biryani");
});

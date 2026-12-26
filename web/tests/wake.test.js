// "Hey Genie": the words, and when the browser may listen for them.
import assert from "node:assert/strict";
import test from "node:test";
import { wakeGreeting } from "../app/greeting.js";
import { afterWakeWords, createWake, withHerName } from "../app/wake.js";

test("hey genie is understood, also when it is misheard, and the rest is the order", () => {
  for (const text of ["Hey Genie", "hey jenny", "Hi Jeannie!", "ok genie", "yo Genie.", "hello jini", "हे जिनी", "है जीनी", "um, hey genie"]) assert.equal(afterWakeWords(text), "", text);
  assert.equal(afterWakeWords("Hey Genie, two masala dosa"), "two masala dosa");
  assert.equal(afterWakeWords("हे जिनी दो मसाला डोसा"), "दो मसाला डोसा");
  assert.equal(afterWakeWords("hey genie hey genie order my usual"), "order my usual");
});

test("other talk does not wake her", () => {
  for (const text of ["genie", "hey", "I like the genie movie", "they genie", "hey general", "hey ginger tea", "Total ₹572. Shall I place the order?", "हाँ जी नहीं", ""]) assert.equal(afterWakeWords(text), null, text);
});

test("the greeting has the name and the time of day", () => {
  assert.equal(wakeGreeting("Kalpesh", "dinner"), "Hi Kalpesh! Dinner में क्या मँगाएँ?");
  assert.equal(wakeGreeting(undefined, "breakfast"), "Hi! Breakfast में क्या मँगाएँ?");
  assert.equal(wakeGreeting("Asha", "lunch"), "Hi Asha! Lunch में क्या मँगाएँ?");
  assert.equal(wakeGreeting("Asha", "late night"), "Hi Asha! क्या मँगाएँ?");
});

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

function setup() {
  const made = [];
  const woken = [];
  const problems = [];
  const timers = [];
  class Recognition {
    constructor() { made.push(this); }
    start() { this.running = true; }
    abort() { this.running = false; }
  }
  const wake = createWake({ Recognition, onWake: (text) => woken.push(text), onProblem: (text) => problems.push(text), wait: () => new Promise((resolve) => timers.push(resolve)) });
  return {
    wake, made, woken, problems,
    hears(text, isFinal, by = made.at(-1)) { by.onresult({ resultIndex: 0, results: [Object.assign([{ transcript: text }], { isFinal })] }); },
    async time() { timers.splice(0).forEach((done) => done()); await settle(); },
  };
}

test("she wakes once, with the whole sentence, and stops listening for the words", async () => {
  const t = setup();
  t.wake.start();
  t.hears("hey genie two", false);
  t.hears("hey genie two masala dosa", true);
  await t.time();
  assert.deepEqual(t.woken, ["two masala dosa"]);
  assert.equal(t.made[0].running, false);
});

test("hey genie alone does not wait for the browser to finish", async () => {
  const t = setup();
  t.wake.start();
  t.hears("hey genie", false);
  assert.deepEqual(t.woken, []);
  await t.time();
  assert.deepEqual(t.woken, [""]);
});

test("after a stop nothing wakes her, not even a late result with her own voice", async () => {
  const t = setup();
  t.wake.start();
  t.hears("hey genie", false);
  t.wake.stop();
  await t.time();
  t.hears("hey genie order a dosa", true, t.made[0]);
  t.made[0].onend();
  await t.time();
  assert.deepEqual(t.woken, []);
  assert.equal(t.made.length, 1);
});

test("the browser ends the listening now and then, so it starts again", async () => {
  const t = setup();
  t.wake.start();
  t.wake.start(); // already listening
  assert.equal(t.made.length, 1);
  t.made[0].onerror({ error: "no-speech" });
  t.made[0].onend();
  await t.time();
  assert.equal(t.made.length, 2);
  t.hears("hey genie", true);
  assert.deepEqual(t.woken, [""]);
});

test("a blocked microphone, or a browser without the service, turns it off and says why", async () => {
  const blocked = setup();
  blocked.wake.start();
  blocked.made[0].onerror({ error: "not-allowed" });
  blocked.made[0].onend();
  await blocked.time();
  assert.equal(blocked.made.length, 1);
  assert.match(blocked.problems[0], /microphone/);

  const broken = setup();
  broken.wake.start();
  for (let i = 0; i < 6; i++) {
    broken.made.at(-1).onerror({ error: "network" });
    broken.made.at(-1).onend();
    await broken.time();
  }
  assert.equal(broken.made.length, 3);
  assert.equal(broken.problems.length, 1);
});

test("her name is always written \"Genie\", but only in the greeting", () => {
  for (const name of ["Jenny", "Jeni", "Jini", "Geni", "genie", "जेनि"]) {
    assert.equal(withHerName(`Hey ${name}, a dosa`), "Hey Genie, a dosa");
    assert.equal(withHerName(name), "Genie");
  }
  assert.equal(withHerName("a dosa for Jenny"), "a dosa for Jenny");
});

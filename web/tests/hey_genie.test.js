// "Hey Genie", part D of round 7: more words, the phone, the window once a day, and teaching her.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { mayInvite, markInvited, neverInvite } from "../app/invitation_film.js";
import { forgetNames, learnedNames, mayBeName, saveNames } from "../app/learned_names.js";
import { createMicrophone } from "../app/microphone.js";
import { HINDI_NAMES } from "../app/spelling.js";
import { createTeacher } from "../app/teacher.js";
import { afterWakeWords, createWake, withHerName } from "../app/wake.js";

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const read = (file) => readFileSync(new URL(`../app/${file}`, import.meta.url), "utf8");
const store = (saved = {}) => ({ saved, getItem: (key) => saved[key] ?? null, setItem(key, value) { saved[key] = String(value); }, removeItem(key) { delete saved[key]; } });

// ---------- More words ----------

test("she wakes with all these words before her name", () => {
  for (const hello of ["Hey", "Hi", "Hello", "Yo", "Look", "Listen", "Okay", "Namaste", "Suno", "Arre", "अरे", "सुनो", "नमस्ते", "हेलो"]) {
    assert.equal(afterWakeWords(`${hello} Genie`), "", hello);
    assert.equal(afterWakeWords(`${hello} Genie, one masala dosa`), "one masala dosa", hello);
  }
});

test("a question to her wakes her too", () => {
  assert.equal(afterWakeWords("How are you, Genie?"), "How are you?");
  assert.equal(afterWakeWords("how are you genie one masala dosa"), "one masala dosa");
  assert.equal(afterWakeWords("कैसी हो जिनी"), "How are you?");
  assert.equal(afterWakeWords("Genie, are you there?"), "");
  assert.equal(afterWakeWords("genie are you there two idli"), "two idli");
});

test("normal talk does not wake her", () => {
  for (const text of ["look at this", "listen to me", "how are you", "are you there", "suno yaar", "I know Jenny", "how are you Asha", "the genie of the lamp"]) assert.equal(afterWakeWords(text), null, text);
});

// ---------- What she learned ----------

test("only something like Hey Genie can become her name", () => {
  for (const good of ["heyjini", "hey jeanie", "Hey Gini!", "hey g knee", "hygiene", "hi jaani", "हे जिन्ना"]) assert.equal(mayBeName(good), true, good);
  for (const bad of ["hey", "hi", "yes", "hey yes", "hey no", "haan", "हे हाँ", "masala dosa", "hey masala dosa", "hey biryani", "हे डोसा", "I want food", "hey you", "hey what is this",
    "okay", "hey hello", "hey one two three four", "", "genie", "hello there", "yesterday", "place the order", "hey order it"]) assert.equal(mayBeName(bad), false, bad);
  for (const name of [...Object.keys(HINDI_NAMES), ...Object.values(HINDI_NAMES)]) assert.equal(mayBeName(name) || mayBeName(`hey ${name}`), false, name);
});

test("at most 6 spellings are kept, each only once, and forget it deletes them", () => {
  const browser = store();
  saveNames(["hey jaani", "Hey Jaani!", "hey gini", "hey", "masala dosa"], browser);
  assert.deepEqual(learnedNames(browser), ["hey jaani", "hey gini"]);
  saveNames(["hey one", "hey ab", "hey bc", "hey cd", "hey de", "hey ef"], browser);
  assert.equal(learnedNames(browser).length, 6);
  assert.equal(learnedNames(browser).at(-1), "hey ef"); // the newest ones stay
  forgetNames(browser);
  assert.deepEqual(learnedNames(browser), []);
});

test("a saved list that somebody changed by hand cannot make a yes her name", () => {
  assert.deepEqual(learnedNames(store({ cravegenie_her_name: '["yes","hey masala dosa","hey jaani",7]' })), ["hey jaani"]);
  assert.deepEqual(learnedNames(store({ cravegenie_her_name: "broken" })), []);
  assert.deepEqual(learnedNames({ getItem() { throw new Error("blocked"); } }), []);
});

test("what she learned counts as her name from then on", () => {
  assert.equal(afterWakeWords("hey jaani, one masala dosa", []), null);
  assert.equal(afterWakeWords("hey jaani, one masala dosa", ["hey jaani"]), "one masala dosa");
  assert.equal(afterWakeWords("Hey Jaani", ["hey jaani"]), "");
  assert.equal(afterWakeWords("they said hey jaani", ["hey jaani"]), null); // only at the start of a sentence
  assert.equal(afterWakeWords("hey jaanihood", ["hey jaani"]), null);
  assert.equal(withHerName("Hey jaani, one dosa", ["hey jaani"]), "Hey Genie, one dosa");
});

// ---------- Teaching ----------

function setupTeacher() {
  const made = [], names = [], timers = [];
  let quiet = 0, problems = 0;
  class Recognition {
    constructor() { made.push(this); }
    start() { this.running = true; }
    abort() { this.running = false; }
  }
  const teacher = createTeacher({ Recognition, onName: (text) => names.push(text), onQuiet: () => { quiet += 1; }, onProblem: () => { problems += 1; },
    wait: (milliseconds) => new Promise((resolve) => timers.push([milliseconds, resolve])) });
  return {
    teacher, made, names, quiet: () => quiet, problems: () => problems,
    hears(text, isFinal = true) { made.at(-1).onresult({ resultIndex: 0, results: [Object.assign([{ transcript: text }], { isFinal })] }); },
    async pass(milliseconds) { for (const [at, done] of timers.splice(0)) if (at <= milliseconds) done(); else timers.push([at, done]); await settle(); },
  };
}

test("every finished sentence is one try, and she says so if nothing comes for 8 seconds", async () => {
  const t = setupTeacher();
  t.teacher.start();
  t.hears("hey ja", false);
  t.hears("hey jaani");
  assert.deepEqual(t.names, ["hey jaani"]);
  await t.pass(8000);
  await t.pass(8000);
  assert.ok(t.quiet() >= 1);
  t.teacher.stop();
  assert.equal(t.made[0].running, false);
  t.hears("hey jaani");
  assert.equal(t.names.length, 1);
});

test("a browser that ends the recognition is started again, but not without permission", async () => {
  const t = setupTeacher();
  t.teacher.start();
  t.made[0].onend();
  await t.pass(300);
  assert.equal(t.made.length, 2);
  t.made[1].onerror({ error: "not-allowed" });
  t.made[1].onend();
  await t.pass(300);
  assert.equal(t.made.length, 2);
  assert.equal(t.problems(), 1);
});

test("the texts do not promise that she knows the person, and say where the words stay", () => {
  const words = read("teach.js") + read("wake_card.js");
  assert.doesNotMatch(words, /only you|your voice is|recogni[sz]es you|voice ?print/i);
  assert.match(words, /only in this browser/);
  assert.match(words, /I did not hear you. Come a little closer\./);
});

// ---------- The phone ----------

function setupWake(options) {
  const made = [], timers = [];
  let clock = 0, slept = 0;
  class Recognition {
    constructor() { made.push(this); }
    start() {}
    abort() {}
  }
  const wake = createWake({ Recognition, onWake() {}, onProblem() {}, onSleep: () => { slept += 1; }, now: () => clock, wait: (milliseconds) => new Promise((resolve) => timers.push([milliseconds, resolve])), ...options });
  return { wake, made, timers, slept: () => slept, at: (time) => { clock = time; }, async ends() { made.at(-1).onend(); const [milliseconds, done] = timers.pop() ?? []; done?.(); await settle(); return milliseconds; } };
}

test("on a phone she starts to listen again at most every 2 seconds", async () => {
  const t = setupWake({ isPhone: true });
  t.wake.start();
  t.at(500);
  assert.equal(await t.ends(), 1500);
  assert.equal(t.made.length, 2);
  t.at(9000);
  assert.equal(await t.ends(), 100); // it has run for a long time
  const laptop = setupWake({});
  laptop.wake.start();
  assert.equal(await laptop.ends(), 100);
});

test("on a phone she stops after 5 minutes without her name, on a laptop she does not", async () => {
  for (const [isPhone, expected] of [[true, 1], [false, 0]]) {
    const t = setupWake({ isPhone });
    t.wake.start();
    t.at(5 * 60000 + 1);
    await t.ends();
    assert.equal(t.slept(), expected);
    assert.equal(t.made.length, 2 - expected);
  }
});

test("a microphone that is still busy after Hey Genie is opened again", async () => {
  let tries = 0;
  const stream = { getTracks: () => [] };
  const microphone = createMicrophone({ isAllowed: async () => true, wait: async () => {}, getStream: async () => { if (++tries === 1) throw Object.assign(new Error("busy"), { name: "NotReadableError" }); return stream; } });
  assert.equal(await microphone.open(), stream);
  const refused = createMicrophone({ isAllowed: async () => true, wait: async () => {}, getStream: async () => { throw Object.assign(new Error("no"), { name: "NotAllowedError" }); } });
  await assert.rejects(refused.open(), { name: "NotAllowedError" });
});

// ---------- The window ----------

test("the window comes once a day, until the user says never", () => {
  const browser = store(), monday = new Date(2026, 11, 28, 10), evening = new Date(2026, 11, 28, 23), tuesday = new Date(2026, 11, 29, 1);
  assert.equal(mayInvite("/", browser, monday), true);
  markInvited(true, browser, monday);
  assert.equal(mayInvite("/", browser, evening), false);
  assert.equal(mayInvite("/", browser, tuesday), true);
  neverInvite(browser);
  assert.equal(mayInvite("/", browser, new Date(2027, 5, 1)), false);
});

test("in a browser that cannot listen for her name, the window comes only once", () => {
  const browser = store();
  markInvited(false, browser, new Date(2026, 11, 28));
  assert.equal(mayInvite("/", browser, new Date(2027, 0, 5)), false);
});

test("the window never comes over a shared link or if Hey Genie is on", () => {
  assert.equal(mayInvite("/order", store()), false);
  assert.equal(mayInvite("/", store({ cravegenie_wake: "on" })), false);
  assert.match(read("invitation.js"), /Do not ask again/);
});

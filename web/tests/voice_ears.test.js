import assert from "node:assert/strict";
import { test } from "node:test";
import { chooseVoice, hearAlone, hearInBrowser } from "../app/voice_ears.js";
import { hearWith } from "../app/voice_live.js";

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const voice = (name, lang) => ({ name, lang });

test("one woman's voice for everything, never a man", () => {
  const hemant = voice("Microsoft Hemant - Hindi (India)", "hi-IN"), ravi = voice("Microsoft Ravi - English (India)", "en-IN");
  const google = voice("Google हिन्दी", "hi-IN"), swara = voice("Microsoft Swara Online (Natural) - Hindi (India)", "hi-IN");
  const heera = voice("Microsoft Heera - English (India)", "en-IN"), phone = voice("Hindi India", "hi_IN");
  assert.equal(chooseVoice([hemant, ravi, heera, google]), google); // she reads English words too
  assert.equal(chooseVoice([hemant, google, swara]), swara);
  assert.equal(chooseVoice([ravi, phone]), phone);
  assert.equal(chooseVoice([hemant, ravi, heera]), heera);
  assert.equal(chooseVoice([hemant, ravi, voice("Google US English", "en-US")]), null);
  assert.equal(chooseVoice([]), null);
});

// A pretend speech recognition of the browser.
function setup() {
  const made = [];
  const timers = [];
  class Recognition {
    constructor() { made.push(this); this.log = []; }
    start(track) { this.log.push(track ? `start ${track}` : "start"); }
    stop() { this.log.push("stop"); }
    abort() { this.log.push("abort"); }
    says(...texts) { this.onresult({ results: texts.map((transcript) => [{ transcript }]) }); }
  }
  return { Recognition, made, timers, wait: (milliseconds) => new Promise((resolve) => timers.push({ milliseconds, resolve })) };
}

test("the words come while the person speaks, and a pause does not end the sentence", async () => {
  const t = setup();
  const shown = [];
  const live = hearInBrowser({ ...t, track: "microphone", onPartial: (text) => shown.push(text) });
  const [ears] = t.made;
  assert.deepEqual([ears.lang, ears.continuous, ears.interimResults, ears.log[0]], ["hi-IN", true, true, "start microphone"]);
  ears.says("क्या तुम");
  ears.says("क्या तुम ", "मुझे डोसा दोगी");
  assert.deepEqual(shown, ["क्या तुम", "क्या तुम मुझे डोसा दोगी"]);
  assert.equal(live.text(), "क्या तुम मुझे डोसा दोगी");
  const answer = live.finish();
  await settle();
  assert.equal(ears.log.at(-1), "stop");
  ears.onend();
  assert.deepEqual(await answer, { text: "क्या तुम मुझे डोसा दोगी", clear: true });
});

test("if the browser ends by itself, she goes on and keeps the words", async () => {
  const t = setup();
  const live = hearInBrowser({ ...t, onPartial() {} });
  t.made[0].says("एक डोसा");
  t.made[0].onerror({ error: "no-speech" });
  t.made[0].onend();
  t.timers[0].resolve();
  await settle();
  assert.equal(t.made.length, 2);
  t.made[1].says("और एक इडली");
  assert.equal(live.text(), "एक डोसा और एक इडली");
});

test("nothing understood is not clear, no answer in time gives the words so far, and a real problem is told", async () => {
  const quiet = setup();
  const one = hearInBrowser({ ...quiet, onPartial() {} }).finish();
  await settle();
  quiet.made[0].onend();
  assert.deepEqual(await one, { text: "", clear: false });

  const slow = setup();
  const live = hearInBrowser({ ...slow, onPartial() {} });
  slow.made[0].says("दो डोसा");
  const two = live.finish();
  await settle();
  slow.timers.at(-1).resolve();
  assert.equal((await two).text, "दो डोसा");

  const broken = setup();
  const three = hearInBrowser({ ...broken, onPartial() {} });
  broken.made[0].onerror({ error: "network" });
  await assert.rejects(three.finish(), /network/);
});

test("after an interruption the sound comes later, so she waits for the end of it", async () => {
  const t = setup();
  const live = hearInBrowser({ ...t, track: "late", delay: 700, onPartial() {} });
  live.finish();
  await settle();
  assert.deepEqual([t.timers[0].milliseconds, t.made[0].log], [700, ["start late"]]);
  t.timers[0].resolve();
  await settle();
  assert.equal(t.made[0].log.at(-1), "stop");
});

test("on a phone the browser listens alone: the sentence ends 1.2 seconds after the last word", async () => {
  const t = setup();
  let begun = 0;
  const { heard } = hearAlone({ ...t, onPartial() {}, onBegin: () => { begun += 1; } });
  t.made[0].says("मुझे");
  t.made[0].says("मुझे डोसा");
  const pauses = t.timers.filter((timer) => timer.milliseconds === 1200);
  assert.deepEqual([pauses.length, begun], [2, 1]);
  pauses[0].resolve(); // new words came after this one
  await settle();
  assert.equal(t.made[0].log.at(-1), "start");
  pauses[1].resolve();
  const answer = (await heard).finish();
  await settle();
  assert.equal(t.made[0].log.at(-1), "stop");
  t.made[0].onend();
  assert.deepEqual(await answer, { text: "मुझे डोसा", clear: true });
});

test("on a phone nobody spoke: null after 8 seconds", async () => {
  const t = setup();
  const { heard } = hearAlone({ ...t, onPartial() {}, onBegin() {} });
  t.timers.find((timer) => timer.milliseconds === 8000).resolve();
  assert.equal(await heard, null);
});

test("what the browser heard is never uploaded to our server", async () => {
  const hear = hearWith(async () => { throw new Error("uploaded"); });
  assert.equal((await hear({ backup: true, live: { finish: async () => ({ text: "डोसा", clear: true }) } })).text, "डोसा");
});

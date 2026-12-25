import assert from "node:assert/strict";
import { test } from "node:test";
import { createVoice, speakable } from "../app/voice.js";

// A fake browser: the test decides what the microphone hears and when speaking ends.
function setup() {
  const log = [];
  const spoken = [];
  const recognition = {
    start() { log.push("listen " + this.lang); },
    abort() { log.push("mic off"); },
  };
  const synthesis = { speak: (utterance) => { log.push("speak"); spoken.push(utterance); }, cancel: () => log.push("quiet"), getVoices: () => [] };
  const heard = [];
  const states = [];
  const voice = createVoice({
    recognition, synthesis, wait: (callback) => callback(),
    makeUtterance: (text) => ({ text }),
    onHeard: (text) => heard.push(text),
    onChange: (change) => states.push(change),
  });
  function hear(text, { confidence = 0.9, isFinal = true } = {}) {
    recognition.onresult({ results: [Object.assign([{ transcript: text, confidence }], { isFinal })] });
  }
  const finishSpeaking = () => spoken.at(-1).onend();
  return { voice, recognition, log, spoken, heard, states, hear, finishSpeaking, listens: () => log.filter((l) => l.startsWith("listen")).length };
}

test("sends clear speech and shows the recognised text", () => {
  const t = setup();
  t.voice.start("hi-IN");
  t.hear("तीन सौ", { isFinal: false });
  assert.equal(t.states.at(-1).text, "तीन सौ");
  assert.deepEqual(t.heard, []);
  t.hear("तीन सौ के अंदर डोसा");
  assert.deepEqual(t.heard, ["तीन सौ के अंदर डोसा"]);
  assert.equal(t.log[0], "listen hi-IN");
});

test("does not listen while Genie thinks or speaks, then listens again by itself", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.hear("order a dosa");
  t.recognition.onend(); // the browser closes the microphone after each sentence
  assert.equal(t.listens(), 1);
  t.voice.speak("Here is your bill.");
  assert.equal(t.states.at(-1).state, "speaking");
  t.recognition.onend();
  t.hear("yes"); // Genie's own voice, or a late result
  assert.deepEqual(t.heard, ["order a dosa"]);
  assert.equal(t.listens(), 1);
  t.finishSpeaking();
  assert.equal(t.listens(), 2);
  assert.equal(t.states.at(-1).state, "listening");
});

test("unclear speech is never sent, so it can never place an order", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.hear("yes?", { confidence: 0.3 });
  assert.deepEqual(t.heard, []);
  assert.match(t.spoken.at(-1).text, /say that again/);
  assert.equal(t.states.at(-1).text, "yes?"); // the user can see what we heard
  t.finishSpeaking();
  assert.equal(t.states.at(-1).state, "listening");
  t.hear("   ");
  assert.deepEqual(t.heard, []);
});

test("asks again in Hindi when Hindi is chosen", () => {
  const t = setup();
  t.voice.start("hi-IN");
  t.hear("हां", { confidence: 0.2 });
  assert.match(t.spoken.at(-1).text, /फिर से/);
  assert.equal(t.spoken.at(-1).lang, "hi-IN");
});

test("some browsers always report 0 for the confidence, which means unknown", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.hear("order a dosa", { confidence: 0 });
  assert.deepEqual(t.heard, ["order a dosa"]);
});

test("silence: listens again twice, then switches off", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.recognition.onend();
  t.recognition.onend();
  assert.equal(t.listens(), 3);
  t.recognition.onend();
  assert.equal(t.listens(), 3);
  assert.equal(t.states.at(-1).state, "off");
});

test("a blocked microphone switches voice off with a clear message", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.recognition.onerror({ error: "not-allowed" });
  t.recognition.onend();
  assert.equal(t.states.at(-1).state, "off");
  assert.match(t.states.at(-1).problem, /microphone/i);
  assert.equal(t.listens(), 1);
});

test("stop: quiet at once, and nothing starts again", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.hear("order a dosa");
  t.voice.speak("Here is your bill.");
  t.voice.stop();
  t.finishSpeaking();
  t.recognition.onend();
  assert.equal(t.listens(), 1);
  assert.equal(t.log.at(-1), "quiet");
  t.voice.speak("late answer");
  assert.equal(t.spoken.length, 1);
});

test("typing pauses the microphone until the answer is spoken", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.voice.pause();
  t.recognition.onend();
  t.hear("yes");
  assert.deepEqual(t.heard, []);
  t.voice.speak("Done.");
  t.finishSpeaking();
  assert.equal(t.listens(), 2);
});

test("changing the language while listening restarts the microphone in that language", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.voice.setLanguage("hi-IN");
  t.recognition.onend();
  assert.equal(t.log.at(-1), "listen hi-IN");
  assert.equal(t.listens(), 2);
});

test("a long answer is spoken in short pieces, and only the last one starts listening", () => {
  const t = setup();
  t.voice.start("en-IN");
  t.hear("menu");
  t.voice.speak("First line.\nSecond line.");
  assert.equal(t.spoken.length, 2);
  t.spoken[0].onend?.(); // a browser skips a handler that is not set
  assert.equal(t.listens(), 1);
  t.spoken[1].onend();
  assert.equal(t.listens(), 2);
});

test("speakable: prices and the bill sound natural", () => {
  assert.equal(speakable("2 x Masala Dosa: Rs 1,686", "en-IN"), "2 Masala Dosa: 1686 rupees");
  assert.equal(speakable("Rs 343 का यह ऑर्डर कर दूँ? (हाँ/नहीं)", "hi-IN"), "343 रुपये का यह ऑर्डर कर दूँ? हाँ या नहीं");
  assert.equal(speakable("Place this order for Rs 343? (yes/no)", "en-IN"), "Place this order for 343 rupees? yes or no");
  assert.equal(speakable("**Great** choice 🍛", "en-IN"), "Great choice");
});

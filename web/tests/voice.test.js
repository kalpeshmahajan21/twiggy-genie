import assert from "node:assert/strict";
import { test } from "node:test";
import { createEndOfSpeech, createInterruption, createSpeaker, createVoice, firstSentence, speakable, toWav } from "../app/voice.js";

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

// A fake browser and server: the test decides what is recorded, what is heard and when speaking ends.
function setup({ ears } = {}) {
  const log = [];
  const sent = [];
  const states = [];
  const shares = [];
  let endRecording, endSpeaking, answerHearing, startSound, talkOver, loseSound, timeIsUp, sayShare;
  const voice = createVoice({
    recorder: {
      record: (onTalk) => { log.push(onTalk ? "watch" : "record"); talkOver = onTalk; return new Promise((resolve, reject) => { endRecording = { resolve, reject }; }); },
      close: () => log.push("mic off"),
    },
    hear: (sound, interrupted) => { log.push("hear " + sound + (interrupted ? " interrupted" : "")); return new Promise((resolve, reject) => { answerHearing = { resolve, reject }; }); },
    speaker: {
      sayWaitLine: (language) => log.push("wait line " + language),
      say: (text, onSound, onBackup, onSaid) => { sayShare = onSaid; log.push("say " + text); startSound = onSound; loseSound = onBackup; return new Promise((resolve) => { endSpeaking = resolve; }); },
      stop: () => log.push("quiet"),
    },
    ears,
    wait: (milliseconds) => { log.push(`timer ${milliseconds}`); return new Promise((resolve) => { timeIsUp = resolve; }); },
    onHeard: (text) => sent.push(text),
    onChange: (status) => states.push(status),
    onSaid: (share) => shares.push(share),
  });
  return {
    voice, log, sent, states, shares,
    says: (share) => sayShare(share),
    count: (word) => log.filter((line) => line.startsWith(word)).length,
    last: () => states.at(-1),
    async record(sound) { endRecording.resolve(sound); await settle(); },
    async micFails(name) { endRecording.reject(Object.assign(new Error(name), { name })); await settle(); },
    async hears(text, clear = true) { answerHearing.resolve({ text, clear }); await settle(); },
    async hearingFails(message) { answerHearing.reject(new Error(message)); await settle(); },
    soundStarts: () => startSound(),
    soundIsLost: () => loseSound(),
    async threeSeconds() { timeIsUp(); await settle(); },
    talksOver: () => talkOver(),
    async spoken() { endSpeaking(); await settle(); },
  };
}

test("a recording becomes text, is shown, and goes to the chat", async () => {
  const t = setup();
  t.voice.start();
  assert.equal(t.last().state, "listening");
  await t.record("sound");
  assert.equal(t.last().state, "thinking");
  await t.hears("250 के अंदर मसाला डोसा");
  assert.deepEqual(t.sent, ["250 के अंदर मसाला डोसा"]);
  assert.equal(t.last().text, "250 के अंदर मसाला डोसा");
});

test("does not record while Genie thinks or speaks, then listens again by itself", async () => {
  const t = setup();
  t.voice.start();
  await t.record("sound");
  await t.hears("order a dosa");
  t.voice.speak("Here is your bill.");
  assert.equal(t.last().state, "speaking");
  assert.equal(t.count("record"), 1);
  await t.spoken();
  assert.equal(t.count("record"), 2);
  assert.equal(t.last().state, "listening");
});

test("unclear speech is never sent, so it can never place an order", async () => {
  const t = setup();
  t.voice.start();
  await t.record("sound");
  await t.hears("", false);
  assert.deepEqual(t.sent, []);
  assert.match(t.log.at(-1), /say .*फिर से/);
  await t.spoken();
  assert.equal(t.last().state, "listening");
});

test("a recording without speech is never sent to the server, and the third one switches voice off", async () => {
  const t = setup();
  t.voice.start();
  await t.record(null);
  await t.record(null);
  assert.equal(t.count("record"), 3);
  await t.record(null);
  assert.equal(t.count("record"), 3);
  assert.equal(t.count("hear"), 0);
  assert.equal(t.last().state, "off");
  assert.equal(t.count("mic off"), 1);
});

test("a blocked or missing microphone gives a clear message", async () => {
  for (const name of ["NotAllowedError", "NotFoundError"]) {
    const t = setup();
    t.voice.start();
    await t.micFails(name);
    assert.equal(t.last().state, "off");
    assert.match(t.last().problem, /microphone/i);
  }
});

test("if the server cannot hear, the message is shown and voice stops", async () => {
  const t = setup();
  t.voice.start();
  await t.record("sound");
  await t.hearingFails("Please type your message.");
  assert.equal(t.last().state, "off");
  assert.equal(t.last().problem, "Please type your message.");
});

test("stop: quiet at once, and a late answer changes nothing", async () => {
  const t = setup();
  t.voice.start();
  await t.record("sound");
  t.voice.stop();
  assert.equal(t.count("mic off"), 1);
  assert.equal(t.count("quiet"), 1);
  await t.hears("yes");
  assert.deepEqual(t.sent, []);
  t.voice.speak("late answer");
  assert.equal(t.count("say"), 0);
  assert.equal(t.last().state, "off");
});

test("typing throws the running recording away until the answer is spoken", async () => {
  const t = setup();
  t.voice.start();
  t.voice.pause();
  await t.record("yes, from the room");
  assert.equal(t.count("hear"), 0);
  t.voice.speak("Done.");
  await t.spoken();
  assert.equal(t.count("record"), 2);
});

test("talking over Genie stops it at once, and the words go to the chat", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("Here is a long answer.");
  t.soundStarts();
  assert.equal(t.count("watch"), 1);
  assert.equal(t.last().text, "You can talk over me.");
  assert.equal(t.talksOver(), true);
  assert.equal(t.count("quiet"), 1);
  assert.equal(t.last().state, "listening");
  await t.spoken(); // the stopped answer ends. It must not start a second recording
  assert.equal(t.count("record"), 1);
  await t.record("sound");
  assert.equal(t.log.at(-1), "hear sound interrupted"); // the server must know, because a yes does not count here
  await t.hears("make it two");
  assert.deepEqual(t.sent, ["make it two"]);
});

test("without an interruption Genie finishes and listens as usual", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("Hello.");
  t.soundStarts();
  await t.record(null); // the watching ends without a word
  assert.equal(t.last().state, "speaking");
  await t.spoken();
  assert.equal(t.last().state, "listening");
  assert.equal(t.count("hear"), 0);
});

test("after stop, talking changes nothing", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("Hello.");
  t.soundStarts();
  t.voice.stop();
  assert.equal(t.talksOver(), false);
  assert.equal(t.last().state, "off");
});

test("the browser's own voice is not watched, because the microphone would hear it", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("Hello."); // soundStarts is never called for the browser's voice
  await t.spoken();
  assert.equal(t.count("watch"), 0);
});

test("if the rest of the answer needs the browser's voice, nobody listens to it", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("A long answer.");
  t.soundStarts();
  t.soundIsLost();
  assert.equal(t.count("mic off"), 1);
  assert.equal(t.last().state, "speaking");
  assert.equal(t.last().text, "");
});

test("no answer after 3 seconds: a short line is played once, in the user's language", async () => {
  for (const [text, language] of [["दो कर दो", "hi"], ["bhai kuch khana do", "hi"], ["two dosas please", "en"]]) {
    const t = setup();
    t.voice.start();
    await t.record("sound");
    await t.hears(text);
    assert.equal(t.count("timer 3000"), 1);
    assert.equal(t.count("wait line"), 0);
    await t.threeSeconds();
    assert.equal(t.log.at(-1), "wait line " + language);
    assert.equal(t.count("timer"), 1);
  }
});

test("a typed message gets the waiting line too, but only with voice on", async () => {
  const t = setup();
  t.voice.pause("a dosa");
  assert.equal(t.count("timer"), 0);
  t.voice.start();
  t.voice.pause("a dosa");
  await t.threeSeconds();
  assert.equal(t.count("wait line en"), 1);
});

test("a quick answer or stop: no waiting line", async () => {
  for (const end of [(voice) => voice.speak("Here."), (voice) => voice.stop()]) {
    const t = setup();
    t.voice.start();
    t.voice.pause("a dosa");
    end(t.voice);
    await t.threeSeconds();
    assert.equal(t.count("wait line"), 0);
  }
});

// ---------- The first sentence is played while the rest is prepared ----------

test("firstSentence: a short start is joined to the next sentence, and nothing gets lost", () => {
  const bill = "Your bill from Chaat Hub 1:\n2 Dosa: 686 rupees\nPlace this order? yes or no";
  assert.deepEqual(firstSentence(bill), ["Your bill from Chaat Hub 1:", "2 Dosa: 686 rupees\nPlace this order? yes or no"]);
  assert.deepEqual(firstSentence("Sure! Here is a very good dosa. It costs 300."), ["Sure! Here is a very good dosa.", "It costs 300."]);
  assert.deepEqual(firstSentence("आपका ऑर्डर हो गया है! लगभग 20 मिनट।"), ["आपका ऑर्डर हो गया है!", "लगभग 20 मिनट।"]);
  assert.deepEqual(firstSentence("It is rated 4.1 and it costs 300 rupees."), ["It is rated 4.1 and it costs 300 rupees."]);
  assert.deepEqual(firstSentence("Done."), ["Done."]);
});

const LONG = "Here is the first sentence. And here is the rest.";

// A fake loudspeaker. The test decides when each sound is ready and when it has been played.
function setupSpeaker() {
  const log = [];
  const sounds = {};
  let ended;
  const speaker = createSpeaker({
    prepare: (text) => { log.push("prepare " + text); return new Promise((resolve, reject) => { sounds[text] = { resolve, reject }; }); },
    play: (sound) => { log.push("play " + sound); return new Promise((resolve) => { ended = resolve; }); },
    playBackup: async (text) => { log.push("browser " + text); },
    playWaitLine: (language) => { log.push("line " + language); return new Promise((resolve) => { ended = resolve; }); },
    silence: () => { log.push("silence"); ended?.(); },
    rest: async () => {},
  });
  const say = () => speaker.say(LONG, () => log.push("sound starts"), () => log.push("backup"));
  return {
    log, speaker, say,
    async ready(text) { sounds[text].resolve(text); await settle(); },
    async fails(text) { sounds[text].reject(new Error("busy")); await settle(); },
    async ends() { ended(); await settle(); },
    since: (count) => log.slice(count),
  };
}

test("both parts are asked for at once, and the first is played before the rest is ready", async () => {
  const t = setupSpeaker();
  const done = t.say();
  await settle();
  assert.equal(t.log.filter((line) => line.startsWith("prepare")).length, 2);
  await t.ready("Here is the first sentence.");
  assert.deepEqual(t.since(2), ["sound starts", "play Here is the first sentence."]);
  await t.ready("And here is the rest.");
  await t.ends();
  assert.deepEqual(t.since(4), ["play And here is the rest."]);
  await t.ends();
  await done;
});

test("an interruption in the first sentence also cancels the rest", async () => {
  const t = setupSpeaker();
  const done = t.say();
  await t.ready("Here is the first sentence.");
  await t.ready("And here is the rest.");
  t.speaker.stop();
  await done;
  assert.deepEqual(t.since(2), ["sound starts", "play Here is the first sentence.", "silence"]);
});

test("if the rest fails, the browser says only the rest", async () => {
  const t = setupSpeaker();
  const done = t.say();
  await t.ready("Here is the first sentence.");
  await t.fails("And here is the rest.");
  await t.ends();
  await done;
  assert.deepEqual(t.since(4), ["backup", "browser And here is the rest."]);
});

test("the answer waits until the waiting line has ended, and stop ends that line", async () => {
  const t = setupSpeaker();
  t.speaker.sayWaitLine("hi");
  t.say();
  await t.ready("Here is the first sentence.");
  assert.equal(t.log.at(-1), "prepare And here is the rest.");
  await t.ends();
  assert.equal(t.log.at(-1), "play Here is the first sentence.");
  t.speaker.stop();
  assert.equal(t.log.at(-1), "silence");
});

test("if the server cannot hear, the browser listens until voice is started again", async () => {
  const answers = ["masala dosa", ""];
  const t = setup({ ears: { listen: async () => answers.shift() ?? new Promise(() => {}), stop() {} } });
  t.voice.start();
  await t.record("sound");
  await t.hearingFails("busy");
  assert.equal(t.last().state, "speaking"); // asks to say it again
  assert.equal(t.last().backup, true);
  await t.spoken();
  await settle();
  assert.deepEqual(t.sent, ["masala dosa"]);
  assert.equal(t.count("record"), 1);
  t.voice.stop();
  t.voice.start();
  assert.equal(t.count("record"), 2);
  assert.equal(t.last().backup, false);
});

test("if the browser cannot listen either, we say so honestly", async () => {
  const t = setup({ ears: { listen: async () => { throw new Error("network"); }, stop() {} } });
  t.voice.start();
  await t.record("sound");
  await t.hearingFails("busy");
  await t.spoken();
  await settle();
  assert.equal(t.last().state, "off");
  assert.match(t.last().problem, /not available.*type/i);
});

// How many pieces of 50 milliseconds until Genie notices that somebody talks. null if never.
function talkOverGenie(...sounds) {
  const isTalking = createInterruption();
  let pieces = 0;
  for (const [count, loudness] of sounds) {
    for (let i = 0; i < count; i += 1) {
      pieces += 1;
      if (isTalking(loudness) !== null) return pieces;
    }
  }
  return null;
}

test("a person is noticed in about a third of a second", () => {
  const pieces = talkOverGenie([20, 0.004], [20, 0.1]);
  assert.ok(pieces > 24 && pieces <= 28, String(pieces));
});

test("a click, a quiet echo and a fan do not interrupt Genie", () => {
  assert.equal(talkOverGenie([20, 0.004], [2, 0.3], [40, 0.004]), null);
  assert.equal(talkOverGenie([20, 0.003], [100, 0.02]), null);
  assert.equal(talkOverGenie([200, 0.08]), null);
});

test("a short word over Genie is a complete recording", () => {
  const isOver = createEndOfSpeech(0.004, true); // the interruption was already heard
  let time = 0;
  while (isOver(time < 200 ? 0.1 : 0.004, time) === null) time += 50;
  assert.ok(time < 1500, String(time));
});

// Loudness every 50 milliseconds, for example [20 pieces, loudness 0.01].
function listenTo(...sounds) {
  const isOver = createEndOfSpeech();
  let time = 0;
  for (const [pieces, loudness] of sounds) {
    for (let i = 0; i < pieces; i += 1, time += 50) {
      const answer = isOver(loudness, time);
      if (answer) return { answer, time };
    }
  }
  return null;
}

test("a recording ends about one second after the last word, not in a short pause", () => {
  const { answer, time } = listenTo([10, 0.003], [20, 0.1], [10, 0.003], [20, 0.1], [60, 0.003]);
  assert.equal(answer, "speech");
  assert.ok(time > 3900 && time < 4500, String(time));
});

test("silence, a loud fan and a click are not speech", () => {
  assert.equal(listenTo([400, 0.003]).answer, "silence");
  assert.equal(listenTo([400, 0.08]).answer, "silence");
  assert.equal(listenTo([10, 0.003], [1, 0.3], [400, 0.003]).answer, "silence");
});

test("short clicks before the person speaks do not end the recording", () => {
  const click = [[2, 0.05], [6, 0.003]];
  const { answer, time } = listenTo([10, 0.003], ...click, ...click, ...click, [40, 0.003], [12, 0.1], [60, 0.003]);
  assert.equal(answer, "speech");
  assert.ok(time > 5000, String(time)); // after the words, not after the clicks
  assert.equal(listenTo([10, 0.003], ...click, ...click, ...click, ...click, [400, 0.003]).answer, "silence");
});

test("a quiet haan of a quarter of a second is speech", () => {
  assert.equal(listenTo([20, 0.003], [5, 0.012], [60, 0.003]).answer, "speech");
});

test("a very long recording is cut, so it always fits the server's limit", () => {
  assert.ok(listenTo([10, 0.003], [2000, 0.1]).time <= 20000);
});

test("speakable: prices and the bill sound natural", () => {
  assert.equal(speakable("Total ₹1,572 है। Order कर दूँ?"), "Total 1572 रुपये है। Order कर दूँ?");
  assert.equal(speakable("2 x Masala Dosa: Rs 1,686"), "2 Masala Dosa: 1686 rupees");
  assert.equal(speakable("**Great** choice 🍛"), "Great choice");
});

test("toWav writes a correct 16 bit header", () => {
  const view = new DataView(toWav(new Float32Array([0, 1, -1]), 16000));
  const word = (at) => String.fromCharCode(...[0, 1, 2, 3].map((i) => view.getUint8(at + i)));
  assert.deepEqual([word(0), word(8), word(36)], ["RIFF", "WAVE", "data"]);
  assert.equal(view.getUint32(24, true), 16000);
  assert.equal(view.getUint32(40, true), 6);
  assert.deepEqual([44, 46, 48].map((at) => view.getInt16(at, true)), [0, 32767, -32767]);
});

test("the speaker reports how much is said, over all parts", async () => {
  const shares = [];
  const speaker = createSpeaker({
    prepare: async (part) => part,
    play: async (sound, onShare) => { onShare(0.5); },
    silence: () => {},
    rest: async () => {},
  });
  await speaker.say("One two. Three four five six seven.", () => {}, () => {}, (share) => shares.push(share));
  assert.equal(shares.at(-1), 1);
  assert.ok(shares.every((share, i) => share > 0 && (!i || share >= shares[i - 1])), shares.join());
});

test("the answer in the chat appears while Genie says it, but a question to say it again does not touch it", async () => {
  const t = setup();
  t.voice.start();
  await t.record("sound");
  await t.hears("order a dosa");
  t.voice.speak("Total 100. Shall I order?");
  t.says(0.4);
  assert.deepEqual(t.shares, [0.4]);
  await t.spoken();
  assert.equal(t.shares.at(-1), 1);
  await t.record("noise");
  t.shares.length = 0;
  await t.hears("", false);
  assert.match(t.last().text, /say that again/); // these words are not in the chat, so the screen shows them
  t.says(0.4);
  assert.deepEqual(t.shares, []);
});

test("after hey genie she greets first and then listens, or does what was said at once", async () => {
  const alone = setup();
  alone.voice.start({ say: "Hi! Dinner?" });
  assert.equal(alone.last().text, "Hi! Dinner?"); // it is not in the chat, so the screen shows it
  assert.equal(alone.count("say Hi! Dinner?"), 1);
  assert.equal(alone.count("record"), 0);
  await alone.spoken();
  assert.equal(alone.last().state, "listening");

  const order = setup();
  order.voice.start({ heard: "two masala dosa" });
  assert.deepEqual(order.sent, ["two masala dosa"]);
  assert.equal(order.last().state, "thinking");
});

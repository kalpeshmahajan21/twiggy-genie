import assert from "node:assert/strict";
import { test } from "node:test";
import { withHerName } from "../app/wake.js";
import { createEndOfSpeech, createInterruption, createSpeaker, createVoice, firstSentence, isEcho, speakable, toWav } from "../app/voice.js";

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

// A fake browser and server: the test decides what is recorded, what is heard and when speaking ends.
function setup({ hasBackup = false, isReady, micOpens = true } = {}) {
  const log = [];
  const sent = [];
  const interrupted = [];
  const states = [];
  const shares = [];
  let changeMic, endRecording, endSpeaking, answerHearing, startSound, talkOver, loseSound, sayShare, beginTalking;
  const timers = {};
  const voice = createVoice({
    recorder: {
      record: ({ backup, onTalk, onBegin, onMic }) => { changeMic = onMic; if (micOpens) onMic?.("open"); log.push((onTalk ? "watch" : "record") + (backup ? " by browser" : "")); talkOver = onTalk; beginTalking = onBegin; return new Promise((resolve, reject) => { endRecording = { resolve, reject }; }); },
      close: () => log.push("mic off"),
    },
    hear: (sound, interrupted) => { log.push("hear " + sound + (interrupted ? " interrupted" : "")); return new Promise((resolve, reject) => { answerHearing = { resolve, reject }; }); },
    speaker: {
      sayWaitLine: (language) => log.push("wait line " + language),
      say: (text, { backup, onSound, onLost, onSaid }) => { sayShare = onSaid; log.push("say " + text + (backup ? " by browser" : "")); startSound = onSound; loseSound = onLost; return new Promise((resolve) => { endSpeaking = resolve; }); },
      stop: () => log.push("quiet"),
    },
    hasBackup, isReady,
    wait: (milliseconds) => { log.push(`timer ${milliseconds}`); return new Promise((resolve) => { timers[milliseconds] = resolve; }); },
    onHeard: (text, understood, at) => { sent.push(text); interrupted.push(at); },
    onChange: (status) => states.push(status),
    onSaid: (share) => shares.push(share),
  });
  return {
    voice, log, sent, interrupted, states, shares,
    says: (share) => sayShare(share),
    count: (word) => log.filter((line) => line.startsWith(word)).length,
    last: () => states.at(-1),
    async record(sound) { endRecording.resolve(sound); await settle(); },
    async micFails(name) { endRecording.reject(Object.assign(new Error(name), { name })); await settle(); },
    async hears(text, clear = true) { answerHearing.resolve({ text, clear }); await settle(); },
    async hearingFails(message) { answerHearing.reject(new Error(message)); await settle(); },
    soundStarts: () => startSound(),
    soundIsLost: () => loseSound(),
    async fiveSeconds() { timers[5000](); await settle(); },
    begins: () => beginTalking(),
    mic: (state) => changeMic(state),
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
  assert.equal(t.last().state, "listening"); // no words: nobody spoke, so she asks nothing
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

test("when the model starts, a short line is played at once and once, in the user's language", async () => {
  for (const [text, language] of [["दो कर दो", "hi"], ["bhai kuch khana do", "hi"], ["two dosas please", "en"]]) {
    const t = setup();
    t.voice.start();
    await t.record("sound");
    await t.hears(text);
    assert.equal(t.count("wait line"), 0); // our code can answer without the model
    t.voice.modelStarts();
    assert.equal(t.log.at(-1), "wait line " + language);
    t.voice.modelStarts();
    assert.equal(t.count("wait line"), 1);
  }
});

test("a typed message gets the waiting line too, but only with voice on", async () => {
  const t = setup();
  t.voice.pause("a dosa");
  t.voice.modelStarts();
  assert.equal(t.count("wait line"), 0);
  t.voice.start();
  t.voice.pause("a dosa");
  t.voice.modelStarts();
  assert.equal(t.count("wait line en"), 1);
});

test("a quick answer or stop: no waiting line", async () => {
  for (const end of [(voice) => voice.speak("Here."), (voice) => voice.stop()]) {
    const t = setup();
    t.voice.start();
    t.voice.pause("a dosa");
    end(t.voice);
    t.voice.modelStarts();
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
  let ended, oneWord;
  const speaker = createSpeaker({
    prepare: (text) => { log.push("prepare " + text); return new Promise((resolve, reject) => { sounds[text] = { resolve, reject }; }); },
    play: (sound) => { log.push("play " + sound); return new Promise((resolve) => { ended = resolve; }); },
    playBackup: async (text, onShare, onStart) => { log.push("browser " + text); onStart(); },
    playWaitLine: (language) => { log.push("line " + language); return new Promise((resolve) => { ended = resolve; }); },
    silence: () => { log.push("silence"); ended?.(); },
    rest: async () => {},
    wait: (milliseconds) => { log.push(`wait ${milliseconds}`); return new Promise((resolve) => { oneWord = resolve; }); },
  });
  const say = (backup) => speaker.say(LONG, { backup, onSound: () => log.push("sound starts"), onLost: () => log.push("lost") });
  return {
    log, speaker, say,
    async ready(text) { sounds[text].resolve(text); await settle(); },
    async fails(text) { sounds[text].reject(new Error("busy")); await settle(); },
    async oneWord() { oneWord(); await settle(); },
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

test("a ready answer waits for the waiting line only one word long, and stop ends that line", async () => {
  const t = setupSpeaker();
  t.speaker.sayWaitLine("hi");
  t.say();
  await t.ready("Here is the first sentence.");
  assert.equal(t.log.at(-1), "wait 300");
  await t.oneWord();
  assert.deepEqual(t.log.slice(-3), ["silence", "sound starts", "play Here is the first sentence."]);
  t.speaker.stop();
  assert.equal(t.log.at(-1), "silence");
});

// How many pieces of 50 milliseconds until Genie notices that somebody talks. null if never.
const within = (pieces, most) => pieces !== null && pieces <= most; // null: she was not stopped
function talkOverGenie(...sounds) {
  return talkOver(createInterruption(), sounds);
}
function talkOver(isTalking, sounds) {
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
  return listenWith(createEndOfSpeech(), sounds);
}
function listenWith(isOver, sounds) {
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
  await speaker.say("One two. Three four five six seven.", { onSaid: (share) => shares.push(share) });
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
  t.voice.speak("Total 100. Shall I order?");
  t.voice.interrupt(); // a tap on Genie, so the user wanted to say something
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

// ---------- One conversation, one voice ----------

const BUSY = { hasBackup: true, isReady: async () => false }; // today's rupees for our voice are used up

test("if our voice is used up, everything comes from the browser from the first word on", async () => {
  const t = setup(BUSY);
  t.voice.start();
  await settle();
  assert.equal(t.count("record by browser"), 1); // the first sentence is not lost
  await t.record("sound");
  await t.hears("masala dosa");
  assert.deepEqual(t.sent, ["masala dosa"]);
  t.voice.modelStarts();
  assert.equal(t.count("wait line"), 0); // that saved line is our other voice
  t.voice.speak("Here.");
  assert.equal(t.log.at(-1), "say Here. by browser");
});

test("a failure is remembered for the whole visit, and she asks only once", async () => {
  let asked = 0;
  const t = setup({ hasBackup: true, isReady: async () => { asked += 1; return true; } });
  t.voice.start();
  await settle();
  await t.record("sound");
  await t.hearingFails("busy");
  assert.equal(t.log.at(-1), "say फिर से बोलिए। by browser");
  await t.spoken();
  assert.equal(t.log.filter((line) => line.startsWith("record")).at(-1), "record by browser");
  t.voice.stop();
  t.voice.start();
  await settle();
  assert.equal(asked, 1);
  assert.equal(t.last().backup, true);
});

test("stop while we still ask if our voice works", async () => {
  const t = setup(BUSY);
  t.voice.start();
  t.voice.stop();
  await settle();
  assert.equal(t.count("record"), 0);
});

test("without any voice service we say so honestly", async () => {
  const none = setup({ isReady: async () => false });
  none.voice.start();
  await settle();
  assert.match(none.last().problem, /not available.*type/i);
  const broken = setup(BUSY);
  broken.voice.start();
  await settle();
  await broken.record("sound");
  await broken.hearingFails("network");
  assert.equal(broken.last().state, "off");
  assert.match(broken.last().problem, /not available.*type/i);
});

test("she asks again in the language of the conversation, and only in one", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("आपका bill ready है।");
  t.voice.interrupt(); // a tap on Genie, so the user wanted to say something
  await t.record("sound");
  await t.hears("", false);
  assert.equal(t.log.at(-1), "say फिर से बोलिए।");
  t.voice.speak("Your bill is ready.");
  t.voice.interrupt();
  await t.record("sound");
  await t.hears("", false);
  assert.equal(t.log.at(-1), "say Please say that again.");
});

test("backup: one voice says the whole answer, and nothing is asked from Sarvam", async () => {
  const t = setupSpeaker();
  await t.say(true);
  assert.deepEqual(t.log, ["browser " + LONG, "sound starts"]);
});

test("if our voice is already known to fail, the browser says all of it", async () => {
  const t = setupSpeaker();
  const done = t.say();
  await t.fails("And here is the rest.");
  await t.ready("Here is the first sentence.");
  await done;
  assert.deepEqual(t.since(2), ["lost", "browser " + LONG, "sound starts"]);
});

test("if our voice fails in the middle, she stops. Another voice never ends her sentence", async () => {
  const t = setupSpeaker();
  const done = t.say();
  await t.ready("Here is the first sentence.");
  await t.fails("And here is the rest.");
  await t.ends();
  await done;
  assert.deepEqual(t.since(4), ["lost"]);
});

// ---------- Talking over her ----------

test("talking over her works with the browser's voice too", async () => {
  const t = setup(BUSY);
  t.voice.start();
  await settle();
  t.voice.speak("Masala Dosa, 286 rupees. Shall I order it?");
  t.soundStarts();
  assert.equal(t.log.at(-1), "watch by browser");
  assert.match(t.last().text, /tap Genie/i);
  t.says(0.4);
  t.talksOver();
  await t.record("sound");
  await t.hears("no, make it three");
  assert.deepEqual([t.sent, t.interrupted], [["no, make it three"], [0.4]]);
});

test("a tap stops her at once and she listens", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("A long answer.");
  t.soundStarts();
  t.says(0.25);
  t.voice.interrupt();
  assert.equal(t.count("quiet"), 1);
  assert.equal(t.last().state, "listening");
  await t.record("sound");
  await t.hears("the cheaper one");
  assert.deepEqual(t.interrupted, [0.25]);
  t.voice.interrupt(); // she does not speak now, so this changes nothing
  assert.equal(t.last().state, "thinking");
});

test("the next normal sentence is not an interruption", async () => {
  const t = setup();
  t.voice.start();
  t.voice.speak("Hello.");
  t.soundStarts();
  await t.spoken();
  await t.record("sound");
  await t.hears("two dosa");
  assert.deepEqual(t.interrupted, [undefined]);
});

test("if the loudspeaker is heard as a person, her own words are not sent", async () => {
  assert.equal(isEcho("मसाला डोसा", "मसाला डोसा, 286 रुपये।"), true);
  assert.equal(isEcho("no, masala dosa", "Masala Dosa, 286 rupees."), false);
  assert.equal(isEcho("", "Masala"), false);
  const t = setup(BUSY);
  t.voice.start();
  await settle();
  t.voice.speak("Masala Dosa, 286 rupees.");
  t.soundStarts();
  t.talksOver();
  await t.record("sound");
  await t.hears("masala dosa");
  assert.deepEqual(t.sent, []);
  assert.equal(t.last().state, "speaking"); // she goes on
});

test("with a loud echo a person has to be louder than the echo, and with no echo a normal voice is enough", () => {
  const echo = [[4, 0.05], [2, 0.01], [6, 0.06], [30, 0.05], [2, 0.02], [30, 0.07]];
  assert.equal(talkOver(createInterruption({ learn: 12 }), echo), null);
  assert.ok(within(talkOver(createInterruption({ learn: 12 }), [...echo, [10, 0.3]]), 82));
  assert.ok(within(talkOver(createInterruption({ learn: 12 }), [[20, 0.003], [10, 0.08]]), 27));
});

test("a short \"No,\" and then a pause is enough to stop her", () => {
  assert.ok(within(talkOverGenie([20, 0.002], [5, 0.15], [11, 0.002], [3, 0.15]), 26));
});

// ---------- A quiet microphone ----------

test("a microphone that is 6 times quieter works: speaking, a pause, and talking over her", () => {
  const { answer, time } = listenTo([10, 0.0005], [20, 0.1 / 6 / 2], [10, 0.0005], [20, 0.1 / 6], [60, 0.0005]);
  assert.equal(answer, "speech");
  assert.ok(time > 3900 && time < 4500, String(time));
  assert.ok(within(talkOver(createInterruption({ usual: 0.1 / 6 }), [[20, 0.0005], [10, 0.1 / 6]]), 27));
});

test("when the voice of this person is known, breathing is not speech", () => {
  const breath = [[10, 0.0005], [8, 0.005], [200, 0.0005]];
  assert.equal(listenWith(createEndOfSpeech(1, false, () => {}, 0.1), breath).answer, "silence");
});

test("nothing heard for 5 seconds: the screen says so, until somebody speaks", async () => {
  const t = setup();
  t.voice.start();
  await t.fiveSeconds();
  assert.equal(t.last().text, "I can't hear you. Check your microphone.");
  t.begins();
  assert.equal(t.last().text, "");
  const quick = setup();
  quick.voice.start();
  quick.begins();
  await quick.fiveSeconds();
  assert.equal(quick.last().text, "");
});

// ---------- A stop that brings no words ----------

const ANSWER = "I found 6 dishes for you. Best rated is 272 rupees from Tiffin Cafe 71. Which one?";
const SPOKEN = ANSWER.replace(" 71", ""); // she says a restaurant without its number

// She is in the middle of the second sentence when something stops her.
async function stopped(options, text = ANSWER, share = 0.5) {
  const t = setup(options);
  await t.voice.start();
  await t.record("sound");
  await t.hears("masala dosa");
  t.voice.speak(text);
  t.soundStarts();
  t.says(share);
  t.talksOver();
  return t;
}

test("after a stop without words she goes on from the start of that sentence", async () => {
  const t = await stopped();
  await t.record(null);
  assert.equal(t.log.at(-1), "say Best rated is 272 rupees from Tiffin Cafe. Which one?");
  assert.equal(t.last().state, "speaking");
  assert.equal(t.sent.length, 1);
});

test("unclear sound after a stop never makes her say \"please say that again\"", async () => {
  const t = await stopped();
  await t.record("noise");
  await t.hears("", false);
  assert.equal(t.log.at(-1), "say Best rated is 272 rupees from Tiffin Cafe. Which one?");
  assert.equal(t.log.some((line) => /say that again|फिर से/.test(line)), false);
});

test("her own sentence from the loudspeaker is no message", async () => {
  const t = await stopped();
  await t.record("noise");
  await t.hears("Best rated is 272 rupees from");
  assert.equal(t.sent.length, 1);
  assert.equal(t.log.at(-1), "say Best rated is 272 rupees from Tiffin Cafe. Which one?");
});

test("a short answer with her own words is still an answer", async () => {
  const t = await stopped({}, ANSWER, 0.9); // she is already asking "Which one?"
  await t.record("sound");
  await t.hears("Best rated.");
  assert.deepEqual(t.sent, ["masala dosa", "Best rated."]);
});

test("after going on, the share is still of the whole answer", async () => {
  const t = await stopped();
  await t.record(null);
  t.soundStarts();
  t.says(0);
  assert.ok(Math.abs(t.shares.at(-1) - SPOKEN.indexOf("Best") / SPOKEN.length) < 0.01);
  t.says(1);
  assert.equal(t.shares.at(-1), 1);
});

test("noise that stops her twice in one answer cannot stop her a third time", async () => {
  const t = await stopped();
  await t.record(null);
  t.soundStarts();
  t.talksOver();
  await t.record(null);
  const watched = t.count("watch");
  t.soundStarts();
  assert.equal(t.count("watch"), watched);
  await t.spoken();
  assert.equal(t.last().state, "listening");
});

test("even one word is her own voice if she was saying it at that moment", async () => {
  for (const [share, heard] of [[0.03, "I found."], [0.98, "Which"], [0.45, "is ₹272 from"]]) {
    const t = await stopped({}, ANSWER, share);
    await t.record("noise");
    await t.hears(heard);
    assert.deepEqual(t.sent, ["masala dosa"], heard);
    assert.equal(t.last().state, "speaking");
  }
});

test("a loudspeaker that stopped her twice does not stop the next answers, but a tap does", async () => {
  const t = await stopped();
  await t.record(null);
  t.soundStarts();
  t.talksOver();
  await t.record(null);
  t.soundStarts();
  await t.spoken();
  await t.record("sound");
  await t.hears("chinese food");
  const watched = t.count("watch");
  t.voice.speak(ANSWER);
  t.soundStarts();
  assert.equal(t.count("watch"), watched);
  assert.equal(t.last().text, "Tap Genie to stop her.");
  t.voice.interrupt();
  assert.equal(t.last().state, "listening");
});

test("one noise long ago is forgotten after a quiet answer", async () => {
  const t = await stopped();
  await t.record(null);
  t.soundStarts();
  await t.spoken();
  for (const share of [0.5, 0.5]) {
    await t.record("sound");
    await t.hears("chinese food");
    t.voice.speak(ANSWER);
    t.soundStarts();
    assert.equal(t.last().text, "You can talk over me.");
    await t.spoken();
  }
});

test("a tap is on purpose, so she stays quiet and listens", async () => {
  const t = await stopped();
  await t.record(null);
  const said = t.count("say");
  t.voice.interrupt();
  await t.record(null);
  assert.equal(t.count("say"), said);
});

test("her misheard name is written as Genie", () => {
  for (const [heard, shown] of [["Hey Jenny, a dosa", "Hey Genie, a dosa"], ["Hygiene, can you order", "Hey Genie, can you order"], ["He jeanni a dosa", "He Genie a dosa"],
    ["हे जेनी, डोसा", "हे Genie, डोसा"], ["jeera rice", "jeera rice"], ["I met Jenny", "I met Jenny"], ["Hey Jenny", "Hey Genie"]]) {
    assert.equal(withHerName(heard), shown);
  }
});

test("the 5 seconds until \"I can't hear you\" begin when the microphone runs, not while the browser asks", async () => {
  const t = setup({ micOpens: false });
  t.voice.start();
  assert.equal(t.last().mic, "opening");
  assert.equal(t.count("timer 5000"), 0);
  t.mic("asking");
  assert.equal(t.last().mic, "asking");
  assert.equal(t.count("timer 5000"), 0);
  t.mic("open");
  assert.equal(t.last().mic, "open");
  await t.fiveSeconds();
  assert.match(t.last().text, /can't hear you/);
});

test("a microphone that is opened again gets new 5 seconds", async () => {
  const t = setup();
  t.voice.start();
  t.mic("opening");
  await t.fiveSeconds(); // of the dead microphone
  assert.equal(t.last().text, "");
  t.mic("open");
  await t.fiveSeconds();
  assert.match(t.last().text, /can't hear you/);
});

test("after X the next talk opens the microphone again", async () => {
  const t = setup();
  t.voice.start();
  t.voice.stop();
  assert.equal(t.last().mic, "opening");
});

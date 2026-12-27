// Voice is only a layer: a recording becomes text, the same chat answers, and the answer is read aloud.
// This file is the logic. The microphone and the loudspeaker are in voice_browser.js.
//
// It is always in one state: off, listening, thinking or speaking.
// While Genie speaks, the microphone only waits for a person who talks over her. No language has to be chosen.
// If our voice service does not work, the browser's own service (backup) listens and speaks for the rest of the visit.
// So one conversation has one voice.

import { readyStart } from "./ready.js";
import { spokenForm } from "./spelling.js";
import { withHerName } from "./wake.js";

const MAX_SILENCES = 3;
const MAX_FALSE_STOPS = 2; // one after the other. After that the loudspeaker is too loud, and only a tap stops her
const LONG_ECHO = 5; // words. A person can answer "best rated" with her words, but not with a whole sentence of hers
export const END_AFTER = 1200; // milliseconds of silence after the last word
export const END_SOON = 700; // the same after a complete sentence, see app/complete.py. A yes is never one
const SHORT_PAUSE = 300; // milliseconds between two words
const ONE_WORD = 300; // milliseconds
const REST_AFTER = 15000; // milliseconds without a word after the last answer. Then the voice closes by itself
const NOT_HEARD_AFTER = 5000; // milliseconds without a word
const HINDI = /[\u0900-\u097f]|\b(hai|haan|nahi|kya|kuch|mujhe|mera|chahiye|karo|kar|ek|aur|ke|bhai)\b/i;
const timer = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));
const languageOf = (text) => (HINDI.test(text) ? "hi" : "en");
const SAY_AGAIN = { hi: "फिर से बोलिए।", en: "Please say that again." };
const NOT_HEARD = "I can't hear you. Check your microphone.";
const NO_VOICE = "Voice is not available right now. Please type your message.";
const MIC_PROBLEMS = {
  NotAllowedError: "The microphone is blocked. Allow it in the browser and try again.",
  NotFoundError: "No microphone was found.",
};

// Makes text sound natural: "2 x Dosa: Rs 1,686" becomes "2 Dosa: 1686 rupees".
export function speakable(text, isHindi = /[\u0900-\u097f]/.test(text)) {
  const rupees = isHindi ? "रुपये" : "rupees";
  return text
    .replace(/(?:Rs\.?|₹)\s*([\d,]*\d)/g, (_, number) => `${number.replaceAll(",", "")} ${rupees}`)
    .replace(/(\d+) x /g, "$1 ")
    .replace(/[*_#`]|\p{Extended_Pictographic}/gu, "")
    .trim();
}

const wordsOf = (text) => text.toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) ?? [];

// Where the sentence begins that she was saying. share: how much of the text was said, from 0 to 1.
export function sentenceStart(text, share) {
  const ends = [...text.matchAll(/[.!?।](?=\s)|\n/g)].map((end) => end.index + 1).filter((end) => end <= share * text.length);
  const start = ends.at(-1) ?? 0;
  return start + text.slice(start).search(/\S|$/);
}

// True if every word is one that Genie just said. Then the microphone heard the loudspeaker, not a person.
export function isEcho(text, said) {
  const own = new Set(wordsOf(said));
  return wordsOf(text).length > 0 && wordsOf(text).every((word) => own.has(word));
}

// True if these are the words that she was saying right when she was stopped. at: the letter where that was.
const NEAR = 12; // letters, because the microphone is a little late
export function isOwnVoice(text, said, at) {
  const words = wordsOf(speakable(text));
  if (!words.length) return false;
  const places = [...said.matchAll(new RegExp(words.join("[^\\p{L}\\p{M}\\p{N}]+"), "giu"))];
  return (words.length >= LONG_ECHO && isEcho(text, said)) || places.some((place) => place.index - NEAR <= at && at <= place.index + place[0].length + NEAR);
}

// onHeard(text, understood, interruptedAt) gets every clear sentence, and what our code understood of it, such as "2 Masala Dosa".
// interruptedAt is how much of her answer (0 to 1) Genie had said, if the person talked over her.
// onChange({state, backup, mic, text, problem}) is for the screen. onSaid(share) tells how much of the answer Genie has said.
// hasBackup: this browser can listen by itself. isReady() asks our server if our voice still works today.
export function createVoice({ recorder, hear, speaker, hasBackup, isReady, onHeard, onChange, onSaid = () => {}, mark = () => {}, wait = timer }) {
  let state = "off";
  let silences = 0;
  let backup = false;
  let turn = 0; // goes up when something new starts, so a late answer from an older turn is ignored
  let language = "hi"; // of the last thing that Genie said
  let original = { text: "", places: [] }; // her answer as it is on the screen
  let answer = ""; // what Genie says now, and how much of it is said
  let said = 0;
  let mic = "opening"; // then "asking" while the browser asks for permission, and "open"
  let micChanges = 0;
  let asked = ""; // the message that the chat works on, until "one second" was said
  let greeting = ""; // the one text that is on the voice screen while she says it
  let isLast = false; // no bill and no question is open after this answer
  let rest = null; // {isOver} while the 15 seconds run
  let hasWord = false; // in this recording
  let falseStops = 0; // how often a noise stopped her, one after the other

  function change(next, details) {
    if (state === "speaking") onSaid(1); // also if a person talks over her: the rest of the answer stays readable
    state = next;
    if (next === "thinking" || next === "off") greeting = "";
    turn += 1;
    show(details);
    return turn;
  }
  const show = (details) => onChange({ state, backup, mic, text: "", problem: "", greeting: state === "speaking" ? greeting : "", ...details });

  // After an order, thanks or bye. Noise does not change the end of the 15 seconds.
  async function startRest() {
    const mine = rest = { isOver: false };
    await wait(REST_AFTER);
    if (rest !== mine) return;
    mine.isOver = true;
    if (state === "listening" && !hasWord) turnOff(); // else the words of this recording decide
  }
  function endRest() {
    isLast = false;
    rest = null;
  }

  function turnOff(problem = "") {
    endRest();
    mic = "opening";
    change("off", { problem });
    recorder.close();
    speaker.stop();
  }

  // interruptedAt: the person stopped Genie, so this sentence belongs to her answer.
  async function listen(interruptedAt) {
    if (rest?.isOver) return turnOff();
    const myTurn = change("listening");
    if (isLast && !rest) startRest();
    hasWord = false;
    let begun = false;
    const onBegin = () => {
      if (turn === myTurn && !begun) show();
      begun = true;
    };
    // The 5 seconds begin when the microphone really runs, and again if it had to be opened again.
    async function onMic(next) {
      if (turn !== myTurn) return;
      const mine = ++micChanges;
      if (mic !== next) {
        mic = next;
        show();
      }
      if (mic !== "open") return;
      await wait(NOT_HEARD_AFTER);
      if (turn === myTurn && mine === micChanges && !begun) show({ text: NOT_HEARD });
    }
    let sound;
    try {
      sound = await recorder.record({ backup, onBegin, onMic, onWord: () => { if (turn === myTurn) hasWord = true; } }); // null if nobody spoke
    } catch (error) {
      if (turn === myTurn) turnOff(MIC_PROBLEMS[error.name] || "The microphone does not work.");
      return;
    }
    if (turn !== myTurn) return;
    if (!sound) return onSilence();
    if (interruptedAt !== undefined) return understand(sound, interruptedAt);
    // A bike or music is loud too. Without words nobody spoke, so she listens on and says nothing.
    understand(sound, undefined, () => (sound.isFull ? onSilence() : listen()));
  }

  function onSilence() {
    silences += 1;
    if (silences < MAX_SILENCES) return listen();
    turnOff("I did not hear anything, so I stopped listening.");
  }

  function pass(text, understood = "", interruptedAt) {
    silences = 0;
    think(text);
    onHeard(text, understood, interruptedAt);
  }

  // The chat works on this message.
  function think(text) {
    endRest();
    asked = text;
    change("thinking", { text });
  }

  // onNoWords: what happens if this was no clear sentence
  async function understand(sound, interruptedAt, onNoWords = sayAgain) {
    const myTurn = change("thinking");
    const isInterruption = interruptedAt !== undefined;
    mark("end of speech", sound.lastWord);
    let heard;
    try {
      heard = await hear(sound, isInterruption);
    } catch (error) {
      if (turn !== myTurn) return;
      if (!hasBackup) return turnOff(error.message);
      if (backup) return turnOff(NO_VOICE);
      backup = true;
      return isInterruption ? onNoWords() : sayAgain(); // these words are lost
    }
    if (turn !== myTurn) return;
    const isHerself = isInterruption && ((backup && isEcho(heard.text, answer)) || isOwn(heard.text, interruptedAt));
    mark("final text");
    if (isHerself || !heard.clear || !heard.text) return onNoWords(); // unclear speech never reaches the chat
    pass(withHerName(heard.text), heard.understood, interruptedAt);
  }

  function sayAgain() {
    endRest(); // the user wanted to say something
    return speak(SAY_AGAIN[language], SAY_AGAIN[language]);
  }

  // The microphone can write her words like the voice says them, or like the screen shows them.
  function isOwn(text, at) {
    return [answer, speakable(original.text)].some((said) => isOwnVoice(text, said, at * said.length));
  }

  // A noise or her own voice stopped her. Nobody said anything, so she goes on with the sentence that was cut.
  function goOn(shown) {
    falseStops += 1;
    speak(original.text, shown, sentenceStart(answer, said), original.places);
  }

  // shown: a text that is not in the chat, so the screen has to show it. from: the letter where she goes on after a false stop
  // places: the restaurants on the page, see spelling.js.
  async function speak(text, shown = "", from = null, places = []) {
    if (state === "off") return;
    const myTurn = change("speaking", { text: shown });
    language = languageOf(text);
    original = { text, places };
    answer = spokenForm(text, places);
    said = shown ? 1 : (from ?? 0) / answer.length; // talking over "say that again" is about nothing in the chat
    const rest = answer.slice(from ?? 0);
    const canTalkOver = falseStops < MAX_FALSE_STOPS;
    await speaker.say(rest, {
      backup,
      onSound() {
        if (turn !== myTurn) return;
        mark("first sound");
        show({ text: shown || (!canTalkOver ? "Tap Genie to stop her." : backup ? "Talk over me, or tap Genie to stop her." : "You can talk over me.") });
        if (canTalkOver) waitForPerson(myTurn, shown);
      },
      onLost() { if (turn === myTurn) backup = true; },
      onSaid(share) {
        if (turn !== myTurn || shown) return;
        said = 1 - (1 - share) * rest.length / answer.length;
        onSaid(said);
      },
    });
    if (turn !== myTurn) return;
    if (canTalkOver && from === null) falseStops = 0; // nothing stopped her this time
    listen();
  }

  // Runs while Genie speaks. If a person talks over her, she is quiet at once and the person is recorded.
  async function waitForPerson(speakingTurn, shown) {
    let myTurn = null;
    let interruptedAt;
    const sound = await recorder.record({ backup, onTalk() {
      if (turn !== speakingTurn) return false;
      interruptedAt = said;
      myTurn = change("listening");
      speaker.stop();
      return true;
    } }).catch(() => null);
    if (myTurn === null || turn !== myTurn) return;
    if (sound) understand(sound, interruptedAt, () => goOn(shown));
    else goOn(shown);
  }

  return {
    // last: this answer asks nothing, see startRest
    speak(text, places, last = false) {
      mark("answer text");
      endRest();
      isLast = last;
      return speak(text, "", null, places);
    },
    // say: she greets first. show: the same with the name of the user, which no ready sound has. heard: the user already said this after "Hey Genie".
    async start({ say, show = say, heard } = {}) {
      endRest();
      silences = 0;
      falseStops = 0;
      if (!backup && (isReady || (say && recorder.open))) { // know it before the first word, so that no sentence is lost
        const myTurn = change("thinking");
        // A computer can be silent for a moment when its microphone opens. So that comes first, and then the greeting.
        const [ready] = await Promise.all([isReady ? isReady() : true, say && recorder.open?.()?.catch(() => {})]);
        if (turn !== myTurn) return;
        backup = !ready;
      }
      if (backup && !hasBackup) return turnOff(NO_VOICE);
      change("listening");
      if (say) {
        greeting = show;
        speak(say, show);
      }
      else if (heard) pass(heard);
      else listen();
    },
    // The model works now, and that takes some seconds. A short saved line says so, once. It is our voice, so not in backup.
    modelStarts() {
      if (state === "thinking" && asked && !backup) speaker.sayWaitLine(languageOf(asked));
      asked = "";
    },
    // A tap on Genie or the space bar: she is quiet at once and listens.
    interrupt() {
      if (state !== "speaking") return;
      const interruptedAt = said;
      speaker.stop();
      listen(interruptedAt);
    },
    // The chat is working on a message, spoken or typed. A running recording is thrown away.
    pause(text) {
      if (state === "listening" || state === "speaking") {
        think(text);
        speaker.stop();
      }
    },
    stop: () => turnOff(),
  };
}

// Splits off the first sentence, so it can be played while the rest is prepared. A very short one is not worth it.
export function firstSentence(text) {
  const ready = readyStart(text);
  if (ready) return ready === text ? [text] : [ready, text.slice(ready.length).trim()];
  const parts = text.match(/^([\s\S]{9,}?(?:[.!?।](?=\s)|(?=\n)))\s+([\s\S]+)$/);
  return parts ? parts.slice(1) : [text];
}

// Reads an answer aloud. The real sounds come from outside: prepare(text) makes our good voice, and playBackup(text)
// is the browser's own voice. Both report the share of the sound that is played.
export function createSpeaker({ prepare, play, playBackup, playWaitLine, silence, rest, isOneSound = () => false, wait = timer }) {
  let current = 0; // goes up with every say and stop, so an old answer that arrives late stays quiet
  let waitLine = null; // ends when the "one second" line has been played

  // backup: use only the browser's voice. onSound is called when she starts to speak, and onLost if our good voice failed.
  // One answer never has two voices: if ours fails in the middle, she stops. The rest is on the screen.
  async function say(text, { backup = false, onSound = () => {}, onLost = () => {}, onSaid = () => {} } = {}) {
    const mine = ++current;
    let hasFailed = false;
    const parts = backup ? [] : (isOneSound(text) ? [text] : firstSentence(text)).map((part) => ({ part, sound: prepare(part).catch(() => { hasFailed = true; }) }));
    // The answer does not wait until "one second" is said to the end.
    async function endWaitLine() {
      const line = waitLine;
      if (!line) return;
      waitLine = null;
      await Promise.race([line, wait(ONE_WORD)]);
      if (mine === current) silence();
    }
    let before = 0; // letters of the parts that are already said
    for (const { part, sound } of parts) {
      const ready = await sound;
      await endWaitLine();
      if (mine !== current) return;
      if (!ready || (!before && hasFailed)) {
        onLost();
        if (before) return rest();
        backup = true;
        break;
      }
      if (!before) onSound();
      await play(ready, (share) => onSaid((before + share * part.length) / text.length));
      if (mine !== current) return;
      before += part.length;
      onSaid(before / text.length);
    }
    if (backup) await endWaitLine();
    if (mine !== current) return;
    if (backup) await playBackup(text, onSaid, () => { if (mine === current) onSound(); });
    if (mine !== current) return;
    onSaid(1);
    await rest();
  }

  return {
    say,
    sayWaitLine(language) { waitLine = playWaitLine(language).catch(() => {}).then(() => { waitLine = null; }); },
    stop() { current += 1; silence(); },
  };
}

// Decides when a recording is over. Call it again and again with the loudness (0 to 1) and the time in milliseconds.
// It answers "speech" 1.2 seconds after the last word (a short pause does not cut a sentence), or 0.7 if isComplete, "silence" if nobody spoke, or null to go on.
// Speech is loud for about 0.2 seconds. A click is shorter, and the quiet after it takes its count away again.
// quietest is the background noise of this room, if it is known. spoke is true if speech was already heard.
// onBegin is called once, when somebody begins to speak.
// usual is how loud this person speaks, if we know it. Then breathing is not speech, and a quiet microphone still works.
// wordAt is when the last new word came. If it stays loud for 1.2 seconds after it, that is noise and not the sentence.
export function createEndOfSpeech(quietest = 1, spoke = false, onBegin = () => {}, usual = 0) {
  let talking = 0;
  let lastLoud = 0;
  let loudSince = 0; // a new part of the sentence can begin after a pause, and its words come a little later
  return (loudness, time, isComplete = false, wordAt = 0) => {
    quietest = Math.min(quietest, Math.max(loudness, 0.001));
    if (loudness > Math.max(3 * quietest, 0.1 * usual)) {
      talking += 1;
      if (time - lastLoud > SHORT_PAUSE) loudSince = time;
      lastLoud = time;
    } else talking = Math.max(0, talking - 1);
    if (!spoke && talking >= 4) {
      spoke = true;
      onBegin();
    }
    if (spoke && (time - lastLoud > (isComplete ? END_SOON : END_AFTER) || time >= 20000)) return "speech";
    if (wordAt && (time - Math.max(wordAt, loudSince) > END_AFTER || time - wordAt > 2 * END_AFTER)) return "speech";
    if (!spoke && ((time >= 8000 && talking === 0) || time >= 20000)) return "silence";
    return null;
  };
}

// Decides if a person talks over Genie. Call it every 50 milliseconds with the loudness.
// It answers null, or the background noise as soon as somebody clearly talks for about a quarter of a second, also with a short pause in it.
// The browser removes most of Genie's own voice from the microphone. What is left is quiet: less than a third of a person's usual voice.
// learn: for so many calls we only measure how loud Genie's voice still is. Then a person has to be clearly louder than that.
export function createInterruption({ usual = 0.1, learn = 0 } = {}) {
  const least = Math.min(0.03, Math.max(0.004, 0.3 * usual));
  let quietest = 1;
  let echo = 0;
  let talking = 0;
  return (loudness) => {
    quietest = Math.min(quietest, Math.max(loudness, 0.001));
    if (learn > 0) {
      learn -= 1;
      echo = Math.max(echo, loudness);
      return null;
    }
    talking = loudness > Math.max(least, 4 * quietest, 2.5 * echo) ? talking + 1 : Math.max(0, talking - 0.25);
    return talking >= 5 ? quietest : null;
  };
}

// A WAV file from samples between -1 and 1. The server can measure the loudness of a WAV easily.
export function toWav(samples, rate) {
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const write = (at, text) => [...text].forEach((letter, i) => view.setUint8(at + i, letter.charCodeAt(0)));
  write(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  write(8, "WAVEfmt ");
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // plain samples
  view.setUint16(22, 1, true); // one channel
  view.setUint32(24, rate, true);
  view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true); // bits
  write(36, "data");
  view.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, sample)) * 32767, true));
  return view.buffer;
}

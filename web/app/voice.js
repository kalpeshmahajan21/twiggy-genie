// Voice is only a layer: a recording becomes text, the same chat answers, and the answer is read aloud.
// This file is the logic. The microphone and the loudspeaker are in voice_browser.js.
//
// It is always in one state: off, listening, thinking or speaking.
// While Genie speaks, the microphone only waits for a person who talks over it. No language has to be chosen.
// If the server cannot hear, the browser's own speech recognition (ears) takes over until voice is started again.

const MAX_SILENCES = 3;
const SAY_AGAIN = "Sorry, please say that again. फिर से बोलिए।";
const NO_VOICE = "Voice is not available right now. Please type your message.";
const MIC_PROBLEMS = {
  NotAllowedError: "The microphone is blocked. Allow it in the browser and try again.",
  NotFoundError: "No microphone was found.",
};

// Makes text sound natural: "2 x Dosa: Rs 1,686" becomes "2 Dosa: 1686 rupees".
export function speakable(text) {
  const rupees = /[\u0900-\u097f]/.test(text) ? "रुपये" : "rupees";
  return text
    .replace(/(?:Rs\.?|₹)\s*([\d,]*\d)/g, (_, number) => `${number.replaceAll(",", "")} ${rupees}`)
    .replace(/(\d+) x /g, "$1 ")
    .replace("(yes/no)", "yes or no").replace("(haan/nahi)", "haan ya nahi").replace("(हाँ/नहीं)", "हाँ या नहीं")
    .replace(/[*_#`]|\p{Extended_Pictographic}/gu, "")
    .trim();
}

// onHeard(text) gets every clear sentence. onChange({state, text, problem}) is for the screen.
export function createVoice({ recorder, hear, speaker, ears, onHeard, onChange }) {
  let state = "off";
  let silences = 0;
  let backup = false; // true: the browser listens instead of the server
  let turn = 0; // goes up when something new starts, so a late answer from an older turn is ignored

  function change(next, details) {
    state = next;
    turn += 1;
    onChange({ state, backup, text: "", problem: "", ...details });
    return turn;
  }

  function turnOff(problem = "") {
    change("off", { problem });
    recorder.close();
    ears?.stop();
    speaker.stop();
  }

  async function listen() {
    const myTurn = change("listening");
    let sound;
    try {
      sound = await (backup ? ears.listen() : recorder.record()); // empty if nobody spoke
    } catch (error) {
      if (turn === myTurn) turnOff(MIC_PROBLEMS[error.name] || (backup ? NO_VOICE : "The microphone does not work."));
      return;
    }
    if (turn !== myTurn) return;
    if (sound) return backup ? pass(sound) : understand(sound);
    silences += 1;
    if (silences < MAX_SILENCES) return listen();
    turnOff("I did not hear anything, so I stopped listening.");
  }

  function pass(text) {
    silences = 0;
    change("thinking", { text });
    onHeard(text);
  }

  async function understand(sound, interrupted = false) {
    const myTurn = change("thinking");
    silences = 0;
    let heard;
    try {
      heard = await hear(sound, interrupted);
    } catch (error) {
      if (turn !== myTurn) return;
      if (!ears) return turnOff(error.message);
      backup = true;
      return speak(SAY_AGAIN);
    }
    if (turn !== myTurn) return;
    if (!heard.clear || !heard.text) return speak(SAY_AGAIN); // unclear speech never reaches the chat
    pass(heard.text);
  }

  async function speak(text) {
    if (state === "off") return;
    const myTurn = change("speaking");
    await speaker.say(speakable(text), () => {
      if (turn !== myTurn || backup) return;
      onChange({ state, backup, text: "You can talk over me.", problem: "" });
      waitForPerson(myTurn);
    });
    if (turn === myTurn) listen();
  }

  // Runs while Genie speaks. If a person talks over it, Genie is quiet at once and the person is recorded.
  async function waitForPerson(speakingTurn) {
    let myTurn = null;
    const sound = await recorder.record(() => {
      if (turn !== speakingTurn) return false;
      myTurn = change("listening");
      speaker.stop();
      return true;
    }).catch(() => null);
    if (myTurn === null || turn !== myTurn) return;
    if (sound) understand(sound, true);
    else listen();
  }

  return {
    speak,
    start() {
      silences = 0;
      backup = false;
      listen();
    },
    // The chat is working on a message, spoken or typed. A running recording is thrown away.
    pause() {
      if (state === "listening" || state === "speaking") {
        change("thinking");
        speaker.stop();
        ears?.stop();
      }
    },
    stop: () => turnOff(),
  };
}

// Decides when a recording is over. Call it again and again with the loudness (0 to 1) and the time in milliseconds.
// It answers "speech" one second after the last word, "silence" if nobody spoke, or null to go on.
// Speech is loud for about 0.2 seconds. A click is shorter, and the quiet after it takes its count away again.
// quietest is the background noise of this room, if it is known. spoke is true if speech was already heard.
export function createEndOfSpeech(quietest = 1, spoke = false) {
  let talking = 0;
  let lastLoud = 0;
  return (loudness, time) => {
    quietest = Math.min(quietest, Math.max(loudness, 0.003));
    if (loudness > 3 * quietest) {
      talking += 1;
      lastLoud = time;
    } else talking = Math.max(0, talking - 1);
    spoke ||= talking >= 4;
    if (spoke && (time - lastLoud > 1000 || time >= 20000)) return "speech";
    if (!spoke && ((time >= 8000 && talking === 0) || time >= 20000)) return "silence";
    return null;
  };
}

// Decides if a person talks over Genie. Call it every 50 milliseconds with the loudness.
// It answers null, or the background noise as soon as somebody clearly talks for about 0.3 seconds.
// The browser removes most of Genie's own voice from the microphone. What is left is quiet, so 0.03 is the least.
export function createInterruption() {
  let quietest = 1;
  let talking = 0;
  return (loudness) => {
    quietest = Math.min(quietest, Math.max(loudness, 0.003));
    talking = loudness > Math.max(0.03, 4 * quietest) ? talking + 1 : Math.max(0, talking - 1);
    return talking >= 6 ? quietest : null;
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

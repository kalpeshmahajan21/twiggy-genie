// Voice is only a layer: a recording becomes text, the same chat answers, and the answer is read aloud.
// This file is the logic. The microphone and the loudspeaker are in voice_browser.js.
//
// It is always in one state: off, listening, thinking or speaking.
// It records only while listening, so Genie never hears itself. No language has to be chosen.

const MAX_SILENCES = 3;
const SAY_AGAIN = "Sorry, please say that again. फिर से बोलिए।";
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
export function createVoice({ recorder, hear, speaker, onHeard, onChange }) {
  let state = "off";
  let silences = 0;
  let turn = 0; // goes up when something new starts, so a late answer from an older turn is ignored

  function change(next, details) {
    state = next;
    turn += 1;
    onChange({ state, text: "", problem: "", ...details });
    return turn;
  }

  function turnOff(problem = "") {
    change("off", { problem });
    recorder.close();
    speaker.stop();
  }

  async function listen() {
    const myTurn = change("listening");
    let sound;
    try {
      sound = await recorder.record(); // null if nobody spoke
    } catch (error) {
      if (turn === myTurn) turnOff(MIC_PROBLEMS[error.name] || "The microphone does not work.");
      return;
    }
    if (turn !== myTurn) return;
    if (sound) return understand(sound);
    silences += 1;
    if (silences < MAX_SILENCES) return listen();
    turnOff("I did not hear anything, so I stopped listening.");
  }

  async function understand(sound) {
    const myTurn = change("thinking");
    silences = 0;
    let heard;
    try {
      heard = await hear(sound);
    } catch (error) {
      if (turn === myTurn) turnOff(error.message);
      return;
    }
    if (turn !== myTurn) return;
    if (!heard.clear || !heard.text) return speak(SAY_AGAIN); // unclear speech never reaches the chat
    change("thinking", { text: heard.text });
    onHeard(heard.text);
  }

  async function speak(text) {
    if (state === "off") return;
    const myTurn = change("speaking");
    await speaker.say(speakable(text));
    if (turn === myTurn) listen();
  }

  return {
    speak,
    start() {
      silences = 0;
      listen();
    },
    // The chat is working on a message, spoken or typed. A running recording is thrown away.
    pause() {
      if (state === "listening" || state === "speaking") {
        change("thinking");
        speaker.stop();
      }
    },
    stop: () => turnOff(),
  };
}

// Decides when a recording is over. Call it again and again with the loudness (0 to 1) and the time in milliseconds.
// It answers "speech" one second after the last word, "silence" if nobody spoke, or null to go on.
export function createEndOfSpeech() {
  let quietest = 1; // the background noise of this room
  let loudPieces = 0;
  let lastLoud = 0;
  return (loudness, time) => {
    quietest = Math.min(quietest, Math.max(loudness, 0.003));
    if (loudness > 3 * quietest) {
      loudPieces += 1;
      lastLoud = time;
    }
    const spoke = loudPieces >= 3;
    if (spoke && (time - lastLoud > 1000 || time >= 20000)) return "speech";
    if (!spoke && time >= 8000) return "silence";
    return null;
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

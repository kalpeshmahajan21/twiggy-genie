// A voice with a pretend microphone, server and loudspeaker. The test decides what happens, and when.
import { createVoice } from "../app/voice.js";

export const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

export function setup({ micReady = Promise.resolve() } = {}) {
  const log = [], sent = [], states = [], timers = {};
  let recording, endRecording, answer, endSpeaking, startSound;
  const voice = createVoice({
    recorder: {
      open: () => { log.push("open mic"); return micReady; },
      record: (options) => { recording = options; options.onMic?.("open"); log.push(options.onTalk ? "watch" : "record"); return new Promise((resolve) => { endRecording = resolve; }); },
      close: () => log.push("mic off"),
    },
    hear: () => { log.push("hear"); return new Promise((resolve) => { answer = resolve; }); },
    speaker: {
      sayWaitLine() {}, stop() {},
      say: (text, { onSound }) => { log.push(`say ${text}`); startSound = onSound; return new Promise((resolve) => { endSpeaking = resolve; }); },
    },
    wait: (time) => new Promise((resolve) => { (timers[time] ??= []).push(resolve); }),
    onHeard: (text) => sent.push(text), onChange: (status) => states.push(status),
  });
  return {
    voice, log, sent, last: () => states.at(-1),
    soundStarts: () => startSound(), word: () => recording.onWord(), talksOver: () => recording.onTalk(),
    async record(sound) { endRecording(sound); await settle(); },
    async hears(text) { answer({ text, clear: Boolean(text) }); await settle(); },
    async spoken() { endSpeaking(); await settle(); },
    async after(time) { timers[time]?.splice(0).forEach((end) => end()); await settle(); },
  };
}

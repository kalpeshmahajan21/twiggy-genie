// The microphone and the loudspeaker. The logic that uses them is in voice.js.
import { hearSound, openLive, readToken, speakText } from "./api";
import { createEndOfSpeech, createInterruption, createSpeaker, createVoice, toWav } from "./voice";
import { loudnessOf } from "./voice_level";
import { createLive, hearWith } from "./voice_live";

const RATE = 16000; // samples per second. Enough for speech, and small to send
const BEFORE = 500; // milliseconds that are kept from before Genie noticed the person
const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

export const canUseVoice = () => Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);

// Gives the microphone in small pieces for the live connection. Returns null if this browser cannot do it.
async function createPieces(stream, onPiece) {
  try {
    const context = new AudioContext({ sampleRate: RATE });
    await context.audioWorklet.addModule("/pcm.js");
    const worklet = new AudioWorkletNode(context, "pcm");
    worklet.port.onmessage = ({ data }) => onPiece(data);
    context.createMediaStreamSource(stream).connect(worklet);
    return context;
  } catch {
    return null;
  }
}

function createRecorder(context, onLoudness, onPartial) {
  let stream = null;
  let pieces = null; // the AudioContext of createPieces
  let recent = []; // the last pieces of 100 milliseconds, from before somebody spoke
  let live = null;

  function onPiece(piece) {
    if (live) live.push(piece);
    else recent = [...recent, piece].slice(-BEFORE / 100);
  }
  function startLive(interrupted) {
    if (!pieces) return;
    live = createLive({ open: openLive, token: readToken(), interrupted, onPartial });
    recent.forEach(live.push);
    recent = [];
  }
  let stopRunning = () => {};

  // Records until the person stops speaking. Returns {live, wav}, or null if nobody spoke. wav() is for when live does not work.
  // With onTalk it first waits until somebody talks over Genie, and then calls onTalk. If that returns false, it stops.
  async function record(onTalk) {
    stopRunning();
    stream ||= await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    pieces ||= await createPieces(stream, onPiece);
    const meter = context.createAnalyser();
    const source = context.createMediaStreamSource(stream);
    source.connect(meter);
    const media = new MediaRecorder(stream);
    const parts = [];
    media.ondataavailable = (event) => parts.push(event.data);

    let begin = performance.now(); // of the part we keep
    const ending = await new Promise((resolve) => {
      const wave = new Float32Array(meter.fftSize);
      const isTalking = createInterruption();
      let isOver = onTalk ? null : createEndOfSpeech(1, false, () => startLive(false));
      const timer = setInterval(() => {
        meter.getFloatTimeDomainData(wave);
        const loudness = loudnessOf(wave);
        if (isOver) onLoudness(loudness); // while Genie speaks, the screen follows her voice instead
        if (!isOver) {
          const background = isTalking(loudness);
          if (background === null) return;
          if (!onTalk()) return finish("silence");
          begin = performance.now() - BEFORE;
          isOver = createEndOfSpeech(background, true);
          startLive(true);
        }
        const answer = isOver(loudness, performance.now() - begin);
        if (answer) finish(answer);
      }, 50);
      function finish(answer) {
        clearInterval(timer);
        source.disconnect();
        media.onstop = () => resolve(answer);
        if (media.state === "inactive") resolve(answer);
        else media.stop();
      }
      stopRunning = () => finish("silence");
      media.start();
    });
    const kept = performance.now() - begin;
    stopRunning = () => {};
    const spoken = live;
    live = null;
    if (ending === "silence") {
      spoken?.cancel();
      return null;
    }
    async function wav() {
      const sound = await new Blob(parts).arrayBuffer();
      const decoded = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(sound); // also changes the rate
      return toWav(decoded.getChannelData(0).slice(-Math.ceil((kept / 1000) * RATE)), RATE);
    }
    return { live: spoken, wav };
  }

  function close() {
    stopRunning();
    pieces?.close();
    pieces = null;
    stream?.getTracks().forEach((track) => track.stop()); // the browser's red microphone sign goes away
    stream = null;
  }

  return { record, close };
}

function createLoudspeaker(context, onLoudness) {
  const meter = context.createAnalyser();
  meter.connect(context.destination);
  let playing = null;
  let backup = null; // the text that the browser reads now
  const waitLines = {}; // saved sounds, so they play at once. Until they are loaded we wait quietly
  for (const language of ["hi", "en"]) {
    fetch(`/wait-${language}.wav`).then((file) => file.arrayBuffer()).then((sound) => context.decodeAudioData(sound))
      .then((line) => { waitLines[language] = line; }).catch(() => {});
  }

  function play(sound, onShare = () => {}) {
    return new Promise((resolve) => {
      playing = context.createBufferSource();
      playing.buffer = sound;
      playing.connect(meter);
      const wave = new Float32Array(meter.fftSize);
      const begin = context.currentTime;
      const timer = setInterval(() => {
        meter.getFloatTimeDomainData(wave);
        onLoudness(loudnessOf(wave));
        onShare(Math.min(1, (context.currentTime - begin) / sound.duration));
      }, 50);
      playing.onended = () => {
        clearInterval(timer);
        onLoudness(0);
        resolve();
      };
      playing.start();
    });
  }

  // One short piece after the other, because Chrome stops in the middle of long ones.
  async function playBackup(text, onShare) {
    const mine = (backup = {});
    const language = /[\u0900-\u097f]/.test(text) ? "hi-IN" : "en-IN";
    const voices = speechSynthesis.getVoices().filter((voice) => voice.lang.replace("_", "-") === language);
    const best = voices.find((voice) => /natural|google/i.test(voice.name)) || voices[0];
    let from = 0; // where this piece begins in the text
    for (const piece of text.split(/\n+|(?<=[.!?।])\s+/).filter(Boolean)) {
      const start = (from = text.indexOf(piece, from));
      if (mine !== backup) return;
      await new Promise((resolve) => {
        playing = new SpeechSynthesisUtterance(piece); // kept, or Chrome can forget it and never call onend
        playing.lang = language;
        if (best) playing.voice = best;
        playing.onboundary = (event) => { // the browser hides the loudness of its own voice, but says when a word starts
          onLoudness(0.12);
          onShare((start + event.charIndex) / text.length);
          setTimeout(() => onLoudness(0.03), 120);
        };
        playing.onend = resolve;
        playing.onerror = resolve;
        speechSynthesis.speak(playing);
      });
    }
  }

  function silence() {
    backup = null;
    if (playing?.stop) playing.stop();
    playing = null;
    window.speechSynthesis?.cancel();
  }

  return createSpeaker({
    prepare: async (text) => context.decodeAudioData(await speakText(text)),
    play, playBackup, silence,
    playWaitLine: async (language) => { if (waitLines[language]) await play(waitLines[language]); },
    rest: () => wait(300), // lets the room go quiet before we listen again
  });
}

// The browser's own speech recognition, the backup for listening. Chrome and Edge have it. It needs one fixed language.
function createEars() {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition) return null;
  let running = null;

  // What the person said, or "" if nobody spoke.
  const listen = () => new Promise((resolve, reject) => {
    let text = "";
    running = new Recognition();
    running.lang = "hi-IN";
    running.onresult = (event) => { text = event.results[0][0].transcript; };
    running.onerror = (event) => { if (!["no-speech", "aborted"].includes(event.error)) reject(new Error(event.error)); };
    running.onend = () => resolve(text); // also called after an error
    running.start();
  });

  return { listen, stop: () => running?.abort() };
}

// onPartial(text) gets the words while the person still speaks. They are only for the screen.
// onLoudness gets the loudness (0 to 1) of the person, or of Genie while she speaks, 20 times a second.
// Call this when the user presses the button: browsers allow sound only after a press.
export function createBrowserVoice({ onHeard, onPartial, onChange, onSaid, onLoudness }) {
  const context = new AudioContext();
  const voice = createVoice({
    recorder: createRecorder(context, onLoudness, onPartial), speaker: createLoudspeaker(context, onLoudness), ears: createEars(),
    hear: hearWith(hearSound), onHeard, onChange, onSaid,
  });
  // After a refresh Chrome allows no sound until the first click. Then this is false.
  async function mayPlay() {
    await Promise.race([context.resume(), wait(400)]);
    return context.state === "running";
  }
  return { ...voice, mayPlay };
}

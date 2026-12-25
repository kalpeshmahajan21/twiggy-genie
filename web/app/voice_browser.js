// The microphone and the loudspeaker. The logic that uses them is in voice.js.
import { hearSound, speakText } from "./api";
import { createEndOfSpeech, createInterruption, createVoice, toWav } from "./voice";

const RATE = 16000; // samples per second. Enough for speech, and small to send
const BEFORE = 500; // milliseconds that are kept from before Genie noticed the person
const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

export const canUseVoice = () => Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);

function createRecorder(context) {
  let stream = null;
  let stopRunning = () => {};

  // Records until the person stops speaking. Returns a WAV, or null if nobody spoke.
  // With onTalk it first waits until somebody talks over Genie, and then calls onTalk. If that returns false, it stops.
  async function record(onTalk) {
    stopRunning();
    stream ||= await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const meter = context.createAnalyser();
    const source = context.createMediaStreamSource(stream);
    source.connect(meter);
    const media = new MediaRecorder(stream);
    const pieces = [];
    media.ondataavailable = (event) => pieces.push(event.data);

    let begin = performance.now(); // of the part we keep
    const ending = await new Promise((resolve) => {
      const wave = new Float32Array(meter.fftSize);
      const isTalking = createInterruption();
      let isOver = onTalk ? null : createEndOfSpeech();
      const timer = setInterval(() => {
        meter.getFloatTimeDomainData(wave);
        const loudness = Math.sqrt(wave.reduce((sum, value) => sum + value * value, 0) / wave.length);
        if (!isOver) {
          const background = isTalking(loudness);
          if (background === null) return;
          if (!onTalk()) return finish("silence");
          begin = performance.now() - BEFORE;
          isOver = createEndOfSpeech(background, true);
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
    if (ending === "silence") return null;
    const sound = await new Blob(pieces).arrayBuffer();
    const decoded = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(sound); // also changes the rate
    return toWav(decoded.getChannelData(0).slice(-Math.ceil((kept / 1000) * RATE)), RATE);
  }

  function close() {
    stopRunning();
    stream?.getTracks().forEach((track) => track.stop()); // the browser's red microphone sign goes away
    stream = null;
  }

  return { record, close };
}

function createSpeaker(context) {
  let playing = null;
  let current = 0; // goes up with every say and stop, so an old answer that arrives late stays quiet

  // onSound is called when our good voice starts. Not for the browser's voice: the microphone would hear that one.
  async function say(text, onSound) {
    const mine = ++current;
    let sound = null;
    try {
      sound = await context.decodeAudioData(await speakText(text));
    } catch {
      // Our voice is busy or over its daily limit. The browser's own voice is the backup.
    }
    if (mine !== current) return;
    if (sound) onSound();
    await (sound ? play(sound) : sayWithBrowser(text));
    await wait(300); // lets the room go quiet before we listen again
  }

  function play(sound) {
    return new Promise((resolve) => {
      playing = context.createBufferSource();
      playing.buffer = sound;
      playing.connect(context.destination);
      playing.onended = resolve;
      playing.start();
    });
  }

  // One short piece after the other, because Chrome stops in the middle of long ones.
  async function sayWithBrowser(text) {
    const mine = current;
    const language = /[\u0900-\u097f]/.test(text) ? "hi-IN" : "en-IN";
    const voices = speechSynthesis.getVoices().filter((voice) => voice.lang.replace("_", "-") === language);
    const best = voices.find((voice) => /natural|google/i.test(voice.name)) || voices[0];
    for (const piece of text.split(/\n+|(?<=[.!?।])\s+/).filter(Boolean)) {
      if (mine !== current) return;
      await new Promise((resolve) => {
        playing = new SpeechSynthesisUtterance(piece); // kept, or Chrome can forget it and never call onend
        playing.lang = language;
        if (best) playing.voice = best;
        playing.onend = resolve;
        playing.onerror = resolve;
        speechSynthesis.speak(playing);
      });
    }
  }

  function stop() {
    current += 1;
    if (playing?.stop) playing.stop();
    playing = null;
    window.speechSynthesis?.cancel();
  }

  return { say, stop };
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

// Call this when the user presses the button: browsers allow sound only after a press.
export function createBrowserVoice({ onHeard, onChange }) {
  const context = new AudioContext();
  return createVoice({
    recorder: createRecorder(context), speaker: createSpeaker(context), ears: createEars(), hear: hearSound, onHeard, onChange,
  });
}

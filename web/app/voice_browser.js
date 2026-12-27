// The microphone and the loudspeaker. The logic that uses them is in voice.js.
import { call, hearSound, openLive, readToken, speakText } from "./api";
import { createMicrophone, createPieces, createSilenceCheck, RATE } from "./microphone";
import { createEndOfSpeech, createInterruption, createSpeaker, createVoice, END_AFTER, END_SOON, toWav } from "./voice";
import { nameSound } from "./name_sound";
import { READY, readyName } from "./ready";
import { chooseVoice, hearAlone, hearInBrowser } from "./voice_ears";
import { evenOut } from "./sound_level";
import { loudnessOf } from "./voice_level";
import { createLive, hearWith } from "./voice_live";
import { createTimes } from "./voice_times";

const BEFORE = 500; // milliseconds that are kept from before Genie noticed the person
const DELAY = 700; // the same for the browser's own recognition: it gets the sound so much later. It also needs time to start
const FULL = 19500; // milliseconds: this recording was as long as it can be
const NO_WORDS = 4000; // so long she stays quiet for a noise, then she goes on with her sentence
const LEARN = 12; // pieces of 50 milliseconds to find out how loud the browser's voice still is in the microphone
const OPENS = 1000; // milliseconds that a greeting waits for the microphone
const SETTLES = 200; // and a moment more, because the loudspeaker can change with it
const wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

const getStream = () => navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
// Some browsers cannot tell. Then we expect a question.
const isAllowed = () => navigator.permissions.query({ name: "microphone" }).then((answer) => answer.state === "granted").catch(() => false);

export const canUseVoice = () => Boolean(navigator.mediaDevices?.getUserMedia && window.MediaRecorder);

function createRecorder(context, onLoudness, onPartial) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const isPhone = /android|iphone|ipad|mobile/i.test(navigator.userAgent);
  let usual = 0; // how loud this person speaks. 0: not known yet
  const microphone = createMicrophone({ getStream, isAllowed });
  const isDead = createSilenceCheck();
  let recordings = 0; // goes up with every new one, so an older one that still waits for the microphone gives up
  let pieces = null; // the AudioContext of createPieces
  let recent = []; // the last pieces of 100 milliseconds, from before somebody spoke
  let live = null;
  let isComplete = false; // the words until now are a whole sentence, so a short pause is enough
  let onFirstWord = () => {}; // of the recording that runs now
  let words = ""; // what was heard until now, and when the last new word came
  let wordAt = 0;

  function onPiece(piece) {
    if (live) live.push(piece);
    else recent = [...recent, piece].slice(-BEFORE / 100);
  }
  function startLive(interrupted) {
    if (!pieces) return null;
    isComplete = false;
    words = "";
    wordAt = 0;
    live = createLive({ open: openLive, token: readToken(), interrupted, onPartial(text, complete) {
      isComplete = complete;
      if (text !== words) wordAt = performance.now();
      if (text) onFirstWord();
      words = text;
      onPartial(text);
    } });
    recent.forEach(live.push);
    recent = [];
    return live;
  }
  let stopRunning = () => {};

  // A copy of the microphone that comes a little later, so the first words of an interruption are not lost.
  function delayedTrack(source) {
    const later = context.createDelay();
    later.delayTime.value = DELAY / 1000;
    const copy = context.createMediaStreamDestination();
    source.connect(later).connect(copy);
    return copy.stream.getAudioTracks()[0];
  }

  // The backup on a phone. There only a tap can stop Genie, because nothing measures the loudness.
  async function recordAlone(onTalk, onBegin, onMic, onWord) {
    if (onTalk) return null;
    if (!(await isAllowed())) { // ask first, so no word is lost. Then only the browser's recognition uses the microphone
      const number = recordings;
      await microphone.open(() => onMic("asking"));
      microphone.close();
      if (number !== recordings) return null;
    }
    onMic("open");
    const alone = hearAlone({ Recognition, onPartial: (text) => { onWord(); onPartial(text); }, onBegin, wait });
    stopRunning = alone.cancel;
    const spoken = await alone.heard;
    return spoken && { live: spoken, backup: true };
  }

  // Records until the person stops speaking. Returns {live, wav}, or null if nobody spoke. wav() is for when live does not work.
  // With onTalk it first waits until somebody talks over Genie, and then calls onTalk. If that returns false, it stops.
  // backup: the browser's own recognition hears the words. onBegin is called when somebody begins to speak.
  // onWord is called when a word was heard. onMic("opening", "asking" or "open") tells if the microphone runs already.
  async function record({ backup, onTalk, onBegin = () => {}, onMic = () => {}, onWord = () => {} }) {
    stopRunning();
    onFirstWord = onWord;
    const number = ++recordings;
    if (backup && isPhone) return recordAlone(onTalk, onBegin, onMic, onWord);
    await context.resume(); // a stopped context gives only silence
    const stream = await microphone.open(() => onMic("asking"));
    await context.resume(); // the question can stop it on a phone
    const made = number === recordings && !backup && !pieces ? await createPieces(stream, onPiece) : null;
    if (number !== recordings) { // closed, or a newer recording runs
      made?.close();
      return null;
    }
    pieces ||= made;
    onMic("open");
    const meter = context.createAnalyser();
    const source = context.createMediaStreamSource(stream);
    source.connect(meter);
    let mine = null; // the live connection of this recording. An older recording can end after this one has begun
    const listenInBrowser = (track, delay) => {
      mine = hearInBrowser({ Recognition, track, delay, wait, onPartial: (text) => { onBegin(); onWord(); onPartial(text); } });
    };
    if (backup && !onTalk) listenInBrowser(stream.getAudioTracks()[0]);
    const later = backup && onTalk && delayedTrack(source);
    const media = new MediaRecorder(stream);
    const parts = [];
    media.ondataavailable = (event) => parts.push(event.data);

    const opened = performance.now();
    let begin = opened; // of the part we keep
    const ending = await new Promise((resolve) => {
      const wave = new Float32Array(meter.fftSize);
      let loudest = 0;
      const isTalking = createInterruption({ usual: usual || undefined, learn: backup ? LEARN : 0 });
      let isOver = onTalk ? null : createEndOfSpeech(1, false, () => {
        onBegin();
        if (!backup) mine = startLive(false);
      }, usual);
      const timer = setInterval(() => {
        meter.getFloatTimeDomainData(wave);
        const loudness = loudnessOf(wave);
        if (isDead(loudness, performance.now() - opened)) return finish("dead");
        if (isOver) onLoudness(loudness); // while Genie speaks, the screen follows her voice instead
        if (!isOver) {
          const background = isTalking(loudness);
          if (background === null) return;
          if (!onTalk()) return finish("silence");
          begin = performance.now() - BEFORE;
          isOver = createEndOfSpeech(background, true, undefined, usual);
          if (backup) listenInBrowser(later, DELAY);
          else mine = startLive(true);
        }
        loudest = Math.max(loudest, loudness);
        const time = performance.now() - begin;
        if (onTalk && mine && !wordAt && time > NO_WORDS) return finish("speech"); // the server has the last word
        const answer = isOver(loudness, time, mine && isComplete, mine && wordAt ? wordAt - begin : 0);
        if (!answer) return;
        usual = answer === "speech" ? loudest / 2 : 0;
        finish(answer);
      }, 50);
      function finish(answer) {
        clearInterval(timer);
        source.disconnect();
        media.onstop = () => resolve(answer);
        if (media.state === "inactive") resolve(answer);
        else media.stop();
      }
      stopRunning = () => finish("stopped");
      media.start();
    });
    if (ending === "dead") { // see microphone.js
      close();
      onMic("opening");
      return record({ backup, onTalk, onBegin, onMic, onWord });
    }
    const kept = performance.now() - begin;
    const lastWord = performance.now() - (mine && isComplete ? END_SOON : END_AFTER);
    if (live === mine) live = null;
    const quietWords = ending === "silence" && backup && mine?.text(); // the browser can hear words that were too quiet for us
    if (ending !== "speech" && !quietWords) {
      mine?.cancel();
      return null;
    }
    async function wav() {
      const sound = await new Blob(parts).arrayBuffer();
      const decoded = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(sound); // also changes the rate
      return toWav(decoded.getChannelData(0).slice(-Math.ceil((kept / 1000) * RATE)), RATE);
    }
    return { live: mine, wav, backup, lastWord, isFull: kept > FULL };
  }

  // Before a greeting. The next recording uses the same microphone.
  async function open() {
    if (await isAllowed()) await Promise.race([microphone.open().then(() => wait(SETTLES)), wait(OPENS)]);
  }

  function close() {
    recordings += 1;
    stopRunning();
    pieces?.close();
    pieces = null;
    microphone.close(); // the browser's red microphone sign goes away
  }

  return { open, record, close, hasBackup: Boolean(Recognition) };
}

// The browser loads its voices late, so we wait for them, but not longer than a second.
async function findVoice() {
  if (!speechSynthesis.getVoices().length) {
    await Promise.race([new Promise((resolve) => speechSynthesis.addEventListener("voiceschanged", resolve, { once: true })), wait(1000)]);
  }
  return chooseVoice(speechSynthesis.getVoices());
}

function createLoudspeaker(context, onLoudness) {
  const meter = context.createAnalyser();
  meter.connect(context.destination);
  let playing = null;
  let backup = null; // the text that the browser reads now
  const woman = window.speechSynthesis ? findVoice() : null; // a promise of the one voice of this visit
  async function decode(file) {
    const sound = await context.decodeAudioData(file);
    evenOut(sound.getChannelData(0), sound.sampleRate); // our voice has one channel
    return sound;
  }
  // Saved sounds, so they play at once. A sentence that is not loaded yet comes from our server like every other one.
  const saved = {};
  const load = (name, file) => fetch(file).then((answer) => answer.arrayBuffer()).then(decode).then((sound) => { saved[name] = sound; }).catch(() => {});
  for (const language of ["hi", "en"]) load(`wait-${language}`, `/wait-${language}.wav`);
  for (const name of Object.keys(READY)) load(name, `/said/${name}.mp3`);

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
  async function playBackup(text, onShare, onStart) {
    const mine = (backup = {});
    const voice = await woman;
    let from = 0; // where this piece begins in the text
    for (const piece of text.split(/\n+|(?<=[.!?।])\s+/).filter(Boolean)) {
      const start = (from = text.indexOf(piece, from));
      if (mine !== backup) return;
      await new Promise((resolve) => {
        playing = new SpeechSynthesisUtterance(piece); // kept, or Chrome can forget it and never call onend
        playing.lang = voice?.lang ?? "hi-IN";
        if (voice) playing.voice = voice;
        if (!start) playing.onstart = onStart;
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
    prepare: async (text) => saved[readyName(text)] ?? decode(nameSound.get(text) ?? await speakText(text)),
    isOneSound: nameSound.isReady,
    play, playBackup, silence,
    playWaitLine: async (language) => { if (saved[`wait-${language}`]) await play(saved[`wait-${language}`]); },
    rest: () => wait(300), // lets the room go quiet before we listen again
  });
}

// Does our voice still work today? Without a clear answer we just try it.
const isReady = () => Promise.race([call("/api/voice/status").then((status) => status.ready, () => true), wait(2000).then(() => true)]);

// onPartial(text) gets the words while the person still speaks. They are only for the screen.
// onLoudness gets the loudness (0 to 1) of the person, or of Genie while she speaks, 20 times a second.
// Call this when the user presses the button: browsers allow sound only after a press.
export function createBrowserVoice({ onHeard, onPartial, onChange, onSaid, onLoudness }) {
  const context = new AudioContext();
  const times = createTimes();
  const recorder = createRecorder(context, onLoudness, onPartial);
  const voice = createVoice({
    recorder, speaker: createLoudspeaker(context, onLoudness), hasBackup: recorder.hasBackup, isReady,
    hear: hearWith(hearSound), onHeard, onChange, onSaid, mark: times.mark,
  });
  // After a refresh Chrome allows no sound until the first click. Then this is false.
  async function mayPlay() {
    await Promise.race([context.resume(), wait(400)]);
    return context.state === "running";
  }
  return { ...voice, mayPlay, times };
}

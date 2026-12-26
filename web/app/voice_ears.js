// The browser's own voice service: one woman's voice, and speech recognition. It is the backup for the days when our voice is used up.

const PAUSE = 1200; // milliseconds after the last word, the same as with our own voice
const SILENCE = 8000; // milliseconds without a word
const LAST_WORDS = 2500; // milliseconds until the final words. Then we take what we have
const WOMEN = [/swara/i, /google/i, /kalpana|lekha|female/i, /^(?!.*(hemant|madhur|rishi|male))/i]; // the best first

// One voice for the whole visit. A Hindi voice also reads English words, but an English voice cannot read Hindi.
// So English is only used if there is no Hindi woman. null: let the browser choose a Hindi voice.
export function chooseVoice(voices) {
  const inLanguage = (language) => voices.filter((voice) => voice.lang.replace("_", "-") === language);
  for (const name of WOMEN) {
    const voice = inLanguage("hi-IN").find((one) => name.test(one.name));
    if (voice) return voice;
  }
  return inLanguage("en-IN").find((one) => /neerja|heera|veena|google|female/i.test(one.name)) ?? null;
}

// Listens to one sentence. It has the same functions as the live connection to our server, see voice_live.js.
// track: the microphone that we already use. delay: how many milliseconds its sound comes later.
export function hearInBrowser({ Recognition, track, delay = 0, onPartial, wait }) {
  let text = "";
  let isOver = false;
  let running, answer, fail;
  const heard = new Promise((resolve, reject) => { answer = resolve; fail = reject; });
  heard.catch(() => {}); // it can fail before anybody waits for it

  function begin() {
    const before = text; // the browser can stop by itself. Then we start again and keep the words
    running = new Recognition();
    running.lang = "hi-IN";
    running.continuous = true;
    running.interimResults = true;
    running.onresult = ({ results }) => {
      text = [before, ...Array.from(results, (result) => result[0].transcript)].map((part) => part.trim()).filter(Boolean).join(" ");
      onPartial(text);
    };
    running.onerror = ({ error }) => {
      if (["no-speech", "aborted"].includes(error)) return;
      isOver = true;
      fail(new Error(error));
    };
    running.onend = async () => {
      if (!isOver) await wait(200);
      if (isOver) answer();
      else begin();
    };
    if (track) running.start(track);
    else running.start();
  }
  begin();

  return {
    push() {}, // it listens by itself
    text: () => text,
    async finish() {
      if (delay) await wait(delay);
      if (!isOver) running.stop();
      isOver = true;
      wait(LAST_WORDS).then(answer);
      await heard;
      return { text, clear: Boolean(text) };
    },
    cancel() {
      isOver = true;
      running.abort();
    },
  };
}

// On a phone only one program can use the microphone, so we cannot measure the loudness. The words tell when a sentence is over.
// heard becomes the finished sentence, or null if nobody spoke.
export function hearAlone({ Recognition, onPartial, onBegin, wait }) {
  let live;
  let words = 0; // goes up with every new word
  const heard = new Promise((resolve) => {
    live = hearInBrowser({ Recognition, wait, async onPartial(text) {
      onPartial(text);
      const mine = ++words;
      if (mine === 1) onBegin();
      await wait(PAUSE);
      if (mine === words) resolve(live);
    } });
    wait(SILENCE).then(() => { if (!words) end(resolve); });
  });
  function end(resolve) {
    live.cancel();
    resolve(null);
  }
  return { heard, cancel: () => live.cancel() };
}

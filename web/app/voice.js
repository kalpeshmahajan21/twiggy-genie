// Voice is only a layer: speech becomes text, the same chat answers, and the answer is read aloud.
// Everything about speech is in this file, so another speech provider can replace it.
//
// It is always in one state: off, listening, thinking (the chat is working) or speaking.
// The microphone counts only while listening, so Genie never hears itself.

export const LANGUAGES = { "en-IN": "English", "hi-IN": "हिंदी" };

const LOWEST_CONFIDENCE = 0.5; // from 0 to 1. Some browsers always say 0, which means unknown
const MAX_SILENCES = 3;
const SAY_AGAIN = { "en-IN": "Sorry, I did not hear that clearly. Please say that again.", "hi-IN": "माफ़ कीजिए, ठीक से सुनाई नहीं दिया। फिर से बोलिए।" };
const PROBLEMS = {
  "not-allowed": "The microphone is blocked. Allow it in the browser and try again.",
  "service-not-allowed": "The microphone is blocked. Allow it in the browser and try again.",
  "audio-capture": "No microphone was found.",
  "network": "Speech recognition is not available in this browser. Try Chrome or Edge.",
  "language-not-supported": "This browser cannot understand this language.",
};

// Makes text sound natural: "2 x Dosa: Rs 1,686" becomes "2 Dosa: 1686 rupees".
export function speakable(text, language) {
  const rupees = language === "hi-IN" ? "रुपये" : "rupees";
  return text
    .replace(/(?:Rs\.?|₹)\s*([\d,]*\d)/g, (_, number) => `${number.replaceAll(",", "")} ${rupees}`)
    .replace(/(\d+) x /g, "$1 ")
    .replace("(yes/no)", "yes or no").replace("(haan/nahi)", "haan ya nahi").replace("(हाँ/नहीं)", "हाँ या नहीं")
    .replace(/[*_#`]|\p{Extended_Pictographic}/gu, "")
    .trim();
}

// onHeard(text) gets every clear sentence. onChange({state, text, problem}) is for the screen.
export function createVoice({ recognition, synthesis, makeUtterance, onHeard, onChange, wait }) {
  let state = "off";
  let language = "en-IN";
  let silences = 0;
  let utterances = []; // kept here, because Chrome can forget an utterance and then never says it ended

  recognition.continuous = false;
  recognition.interimResults = true;

  function change(next, details) {
    state = next;
    onChange({ state, text: "", problem: "", ...details });
  }

  function listen() {
    change("listening");
    recognition.lang = language;
    try {
      recognition.start();
    } catch {
      // The last session is still closing. onend comes next and listens again.
    }
  }

  function speak(text, heard = "") {
    if (state === "off") return;
    recognition.abort();
    const spokenLanguage = /[\u0900-\u097f]/.test(text) ? "hi-IN" : language;
    const voices = synthesis.getVoices();
    const voice = voices.find((one) => one.lang.replace("_", "-") === spokenLanguage);
    const problem = voices.length && !voice ? `This device has no ${LANGUAGES[spokenLanguage]} voice. Please read the answer.` : "";
    change("speaking", { problem, text: heard });

    // Short pieces, because Chrome stops in the middle of long ones.
    const pieces = speakable(text, spokenLanguage).split(/\n+|(?<=[.!?।])\s+/).filter(Boolean);
    const current = pieces.map(makeUtterance);
    utterances = current;
    const finish = () => wait(() => {
      if (state === "speaking" && utterances === current) listen();
    });
    if (!current.length) return finish();
    for (const utterance of current) {
      utterance.lang = spokenLanguage;
      if (voice) utterance.voice = voice;
      synthesis.speak(utterance);
    }
    current.at(-1).onend = finish;
    current.at(-1).onerror = finish;
  }

  recognition.onresult = (event) => {
    if (state !== "listening") return;
    const result = event.results[event.results.length - 1];
    const { transcript, confidence } = result[0];
    const text = transcript.trim();
    if (!text) return;
    silences = 0;
    if (!result.isFinal) return onChange({ state, text, problem: "" });
    if (confidence > 0 && confidence < LOWEST_CONFIDENCE) return speak(SAY_AGAIN[language], text); // never sent to the chat
    change("thinking", { text });
    onHeard(text);
  };

  // The browser closes the microphone after each sentence and after some silence.
  recognition.onend = () => {
    if (state !== "listening") return;
    silences += 1;
    if (silences < MAX_SILENCES) listen();
    else change("off", { problem: "I did not hear anything, so I stopped listening." });
  };

  recognition.onerror = (event) => {
    if (state !== "off" && PROBLEMS[event.error]) change("off", { problem: PROBLEMS[event.error] });
  };

  return {
    speak,
    start(newLanguage) {
      language = newLanguage;
      silences = 0;
      listen();
    },
    setLanguage(newLanguage) {
      language = newLanguage;
      if (state !== "listening") return;
      silences = 0;
      recognition.abort(); // onend listens again, in the new language
    },
    // The chat is working on a message, spoken or typed.
    pause() {
      if (state === "off") return;
      change("thinking");
      recognition.abort();
      synthesis.cancel();
    },
    stop() {
      change("off");
      recognition.abort();
      synthesis.cancel();
    },
  };
}

const browserRecognition = () => window.SpeechRecognition || window.webkitSpeechRecognition;

export const canUseVoice = () => Boolean(browserRecognition() && window.speechSynthesis);

export function createBrowserVoice({ onHeard, onChange }) {
  const Recognition = browserRecognition();
  return createVoice({
    recognition: new Recognition(),
    synthesis: window.speechSynthesis,
    makeUtterance: (text) => new SpeechSynthesisUtterance(text),
    wait: (callback) => setTimeout(callback, 300), // lets the loudspeaker go quiet first
    onHeard,
    onChange,
  });
}

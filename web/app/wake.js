// "Hey Genie": the browser's own speech recognition listens for the words, so it costs us nothing and our server hears nothing.
const HELLO = "hey|hi|hii|hello|he|hay|aye|ay|aey|ok|okay|yo|हे|है|हाय|हेलो|हैलो|ओके|ए";
const GENIE = "genie|genies|geni|geenie|jeni|jenie|jeany|jeannie|jeanni|jeanie|jeanne|jenny|jennie|jini|jinni|jinny|ginny|ginni|जिनी|जीनी|जिन्नी|जेनी|जैनी|जीनि|जिनि|जेनि|जैनि|जेन्नी|जेनीं";
const WAKE = new RegExp(`(?:^|[\\s,.!?])(?:${HELLO})[\\s,.!]*(${GENIE})(?=$|[\\s,.!?।])`, "gi"); // "heyjini" too. \b does not know Hindi letters
const PERSON = /^(?:jen|jean|gin|जे|जै)/i; // "Jenny" can be a person. Then the words must begin a sentence
const BEGINS = /(?:^|[.!?।])[\s,]*(?:(?:um+|uh+|so|and|और)[\s,]+)*$/i;

// Speech recognition writes her name in many ways. On the screen it is always "Genie". app/hearing.py has the same names.
const NAME_AT_START = new RegExp(`^(\\s*(?:(?:${HELLO})[\\s,.!]*)?)(?:${GENIE})(?=$|[\\s,.!?।])`, "i");
export const withHerName = (text) => text.replace(/^\s*(?:hygiene|हाइजीन)(?=$|[\s,.!?।])/i, "Hey Genie").replace(NAME_AT_START, (_, hello) => `${hello}${/\S$/.test(hello) ? " " : ""}Genie`);

// What was said after "Hey Genie": "" if nothing came after it, null if the words were not said.
export function afterWakeWords(text) {
  const last = [...text.matchAll(WAKE)].findLast((one) => !PERSON.test(one[1]) || BEGINS.test(text.slice(0, one.index)) || afterWakeWords(text.slice(0, one.index)) === "");
  return last ? text.slice(last.index + last[0].length).replace(/^[\s,.!?।]+/, "") : null;
}

const PAUSE = 900; // milliseconds without a new word: then the sentence is over
const MOST_FAILURES = 3; // one after the other
const timer = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

const IDEAS = 5; // the browser is not sure what it heard, so we read its five best ideas

// Recognition is the browser's class. onWake(text) gets the words after "Hey Genie". onProblem(text): it cannot listen at all.
// onHeard: her name was heard, but the sentence can still go on. onReady(true or false): the browser really listens now, or not.
export function createWake({ Recognition, onWake, onProblem, onHeard = () => {}, onReady = () => {}, wait = timer }) {
  let running = null; // what comes from an older one is ignored
  let failures = 0;

  function stop() {
    const old = running;
    running = null;
    old?.abort();
    onReady(false);
  }

  function wake(text) {
    stop(); // before she speaks, so she never hears herself
    failures = 0;
    onWake(text);
  }

  function start() {
    if (running) return;
    const mine = new Recognition();
    running = mine;
    let words = 0; // how many results came
    let failed = false;
    let heard = false;
    mine.maxAlternatives = IDEAS;
    mine.onaudiostart = () => { if (running === mine) onReady(true); };
    mine.continuous = true;
    mine.interimResults = true;
    mine.lang = "en-IN";
    mine.onresult = async (event) => {
      if (running !== mine) return;
      failures = 0;
      words += 1;
      const now = words;
      const newest = [...event.results].slice(event.resultIndex);
      const ideas = Array.from({ length: IDEAS }, (_, i) => afterWakeWords(newest.map((result) => (result[i] ?? result[0]).transcript).join(" ")));
      const text = ideas.find((idea) => idea !== null) ?? null;
      if (text === null) return;
      if (!heard) onHeard();
      heard = true;
      if (newest.at(-1).isFinal) return wake(text);
      await wait(PAUSE);
      if (running === mine && words === now) wake(text);
    };
    mine.onerror = ({ error }) => {
      if (running !== mine || ["no-speech", "aborted"].includes(error)) return;
      failed = true;
      failures = ["not-allowed", "service-not-allowed", "audio-capture"].includes(error) ? MOST_FAILURES : failures + 1;
    };
    mine.onend = async () => { // Chrome ends it now and then
      if (running !== mine) return;
      if (failed && failures >= MOST_FAILURES) {
        running = null;
        failures = 0;
        return onProblem("“Hey Genie” cannot listen here. Allow the microphone, or use the button.");
      }
      await wait(100); // short, because nobody hears her name in this time
      if (running !== mine) return;
      running = null;
      start();
    };
    mine.start();
  }

  return { start, stop };
}

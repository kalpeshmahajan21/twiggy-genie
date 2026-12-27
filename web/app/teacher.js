// Listens while the user says "Hey Genie" three times. The browser writes down what it hears, see learned_names.js.
const QUIET_AFTER = 8000; // milliseconds without a word
const AGAIN_AFTER = 300; // Chrome on a phone ends after every sentence
const timer = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds));

export function createTeacher({ Recognition, onName, onQuiet, onProblem, wait = timer }) {
  let running = null;
  let heard = 0; // goes up with every word, so an old timer knows that it is too late

  async function waitForWords() {
    const mine = ++heard;
    await wait(QUIET_AFTER);
    if (!running || mine !== heard) return;
    onQuiet();
    waitForWords();
  }

  function listen() {
    const mine = running = new Recognition();
    let isRefused = false;
    mine.lang = "en-IN";
    mine.continuous = true;
    mine.interimResults = true;
    mine.onresult = (event) => {
      if (running !== mine) return;
      waitForWords();
      for (const result of [...event.results].slice(event.resultIndex)) if (result.isFinal) onName(result[0].transcript);
    };
    mine.onerror = ({ error }) => { isRefused ||= ["not-allowed", "service-not-allowed", "audio-capture"].includes(error); };
    mine.onend = async () => {
      if (running !== mine) return;
      if (isRefused) {
        running = null;
        return onProblem();
      }
      await wait(AGAIN_AFTER);
      if (running === mine) listen();
    };
    mine.start();
  }

  return {
    start() {
      listen();
      waitForWords();
    },
    stop() {
      const old = running;
      running = null;
      old?.abort();
    },
  };
}

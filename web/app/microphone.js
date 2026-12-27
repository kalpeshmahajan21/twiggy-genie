// Opens and closes the microphone. What is done with its sound is in voice_browser.js.
//
// Right after the FIRST permission some computers and phones give a microphone that stays silent for ever. We do not know why.
// Closing and opening it again helps, so our code does that once by itself.

export const RATE = 16000; // samples per second. Enough for speech, and small to send
const SLOW_FILE = 1500; // milliseconds that we wait for /pcm.js
const FREE_AFTER = 600; // milliseconds
const DEAD_AFTER = 4500; // milliseconds with nothing but zeros. A little before "I can't hear you"

// getStream() opens the microphone. isAllowed() tells if the browser will do that without a question.
export function createMicrophone({ getStream: ask, isAllowed, wait = (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds)) }) {
  // On a phone the recognition for "Hey Genie" can still hold the microphone for a moment. The normal voice is more important, so we try again.
  const getStream = () => ask().catch(async (error) => {
    if (!["NotReadableError", "AbortError"].includes(error.name)) throw error;
    await wait(FREE_AFTER);
    return ask();
  });
  let opened = null; // a promise of the stream, so two recordings that start together share it
  let wasAllowed = false;
  const stop = (stream) => stream.getTracks().forEach((track) => track.stop());

  async function start(onQuestion) {
    const isFirst = !wasAllowed && !(await isAllowed());
    if (isFirst) onQuestion();
    const stream = await getStream();
    wasAllowed = true;
    if (!isFirst) return stream;
    stop(stream);
    return getStream();
  }

  return {
    open(onQuestion = () => {}) {
      if (!opened) {
        const mine = opened = start(onQuestion);
        mine.catch(() => { if (opened === mine) opened = null; }); // the next press asks again
      }
      return opened;
    },
    // Also while the question is still open: then the microphone is closed as soon as it comes.
    close() {
      opened?.then(stop, () => {});
      opened = null;
    },
  };
}

// Call it again and again with the loudness and the milliseconds since the microphone runs.
// It is true once, if there was nothing but zeros. Even a quiet room is never exactly zero.
export function createSilenceCheck() {
  let isKnown = false; // it works, or we have already said that it does not
  return (loudness, time) => {
    if (isKnown || (loudness === 0 && time < DEAD_AFTER)) return false;
    isKnown = true;
    return loudness === 0;
  };
}

// Gives the microphone in small pieces for the live connection. Returns null if this browser cannot do it, or if the file
// is slow. Then the whole recording is sent at the end, and the next recording tries it again.
export async function createPieces(stream, onPiece) {
  try {
    const context = new AudioContext({ sampleRate: RATE });
    const isLoaded = await Promise.race([context.audioWorklet.addModule("/pcm.js").then(() => true), new Promise((resolve) => setTimeout(resolve, SLOW_FILE))]);
    if (!isLoaded) {
      context.close();
      return null;
    }
    const worklet = new AudioWorkletNode(context, "pcm");
    worklet.port.onmessage = ({ data }) => onPiece(data);
    context.createMediaStreamSource(stream).connect(worklet);
    return context;
  } catch {
    return null;
  }
}

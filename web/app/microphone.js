// Opens and closes the microphone. What is done with its sound is in voice_browser.js.
//
// Right after the FIRST permission some computers and phones give a microphone that stays silent for ever. We do not know why.
// Closing and opening it again helps, so our code does that once by itself.

const DEAD_AFTER = 4500; // milliseconds with nothing but zeros. A little before "I can't hear you"

// getStream() opens the microphone. isAllowed() tells if the browser will do that without a question.
export function createMicrophone({ getStream, isAllowed }) {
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

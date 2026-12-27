// "Hi Kalpesh! Lunch में क्या मँगाएँ?" as a sound that is made before she needs it, and kept for this visit.
// The name goes only to the voice, never to the AI model. The sound counts in the daily limits like every other one.
import { speakText } from "./api.js";
import { wakeGreeting } from "./greeting.js";

export function createNameSound(makeSound) {
  const asked = {}; // text: a promise, so the same sentence is made only once
  const sounds = {};
  const isReady = (text) => text in sounds;
  return {
    prepare: (text) => (asked[text] ??= makeSound(text).then((sound) => { sounds[text] = sound; }).catch(() => {})),
    isReady,
    get: (text) => sounds[text]?.slice(0), // a copy, because the browser empties the sound that it decodes
    // The greeting with the name if its sound is there, else the ready one without a name.
    toSay(name, meal) {
      const withName = wakeGreeting(name, meal);
      return isReady(withName) ? withName : wakeGreeting("", meal);
    },
  };
}
export const nameSound = createNameSound(speakText);

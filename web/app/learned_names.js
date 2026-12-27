// How this browser writes "Hey Genie" when this user says it, such as "heyjini". It is saved only in this browser.
// It is no voice recognition of a person: everybody who says these words wakes her.
import SPOKEN from "./spoken_names.json" with { type: "json" };

const SAVED = "cravegenie_her_name";
const MOST = 6;
const wordsOf = (text) => text.toLowerCase().match(/[\p{L}\p{M}\p{N}]+/gu) ?? [];
const setOf = (words) => new Set(words.trim().split(/\s+/));

const HELLO = setOf("hey hi hii hello he hay aye ay aey ok okay yo look listen namaste suno are arre हे है हाय हेलो हैलो ओके ए अरे सुनो नमस्ते");
const YES_OR_NO = setOf(`yes yeah yep yup sure confirm no nope not haan haa han ha ji nahi nahin mat done order place cancel stop
  हाँ हां हा जी नहीं ना मत बिल्कुल पक्का यस नो ऑर्डर कर दो करो`);
const NORMAL = setOf(`you there this that what how who i we it is me my the a an all guys everyone everybody bro yaar bhai friend now please want need food
  can could will would have has am was be to of in on for with and or but good morning evening night one two three four some something anything
  genie jenny history himself herself yesterday today tomorrow welcome thanks thank मैं तुम आप यह वह क्या कौन कैसे भाई यार दोस्त एक अभी खाना`);
const DISH = new Set(Object.entries(SPOKEN.names).flat().flatMap(wordsOf));

// 2 to 4 words that begin with a hello, or one long word. Never a dish, a yes, a no, or only normal words.
export function mayBeName(text) {
  const words = wordsOf(text);
  if (!words.length || words.length > 4 || words.some((word) => DISH.has(word) || YES_OR_NO.has(word))) return false;
  if (words.length === 1) return words[0].length >= 6 && /^(?:h[aeiy]|yo|ok|हे|है|हा)/.test(words[0]) && !HELLO.has(words[0]) && !NORMAL.has(words[0]);
  return HELLO.has(words[0]) && !words.slice(1).every((word) => HELLO.has(word) || NORMAL.has(word));
}

export function learnedNames(store) {
  try {
    const saved = JSON.parse((store ?? localStorage).getItem(SAVED) ?? "[]");
    return saved.filter((name) => typeof name === "string" && mayBeName(name)).slice(-MOST);
  } catch {
    return []; // nothing is saved, or the browser does not allow it
  }
}

export function saveNames(names, store) {
  const all = [...learnedNames(store), ...names.filter(mayBeName).map((name) => wordsOf(name).join(" "))];
  try {
    (store ?? localStorage).setItem(SAVED, JSON.stringify([...new Set(all)].slice(-MOST)));
  } catch {} // then she knows only the usual spellings
}

export function forgetNames(store) {
  try {
    (store ?? localStorage).removeItem(SAVED);
  } catch {}
}

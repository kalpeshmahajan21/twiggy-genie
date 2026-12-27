import SPOKEN from "./spoken_names.json" with { type: "json" };
import { speakable } from "./voice.js";

// How the voice says the names. The screen always shows the name of the menu.
// In a Hindi sentence a name is written in Hindi letters, because the voice reads English letters there in a strange way.
// "Large" stays English: we listened to all of them, and "लार्ज" comes out as "laj".
// Our server reads the same file (app/spoken.py), so it can start the sound before we ask.
export const HINDI_NAMES = SPOKEN.names;
const HINDI_SIZES = SPOKEN.sizes;
const ENGLISH_WORDS = SPOKEN.words; // only what the voice says wrong

const either = (words) => words.toSorted((a, b) => b.length - a.length).join("|");
const NAME = new RegExp(`(?<![A-Za-z])(${either(Object.keys(HINDI_NAMES))})(?![A-Za-z])`, "gi");
const SIZE = new RegExp(`\\((${either(Object.keys(HINDI_SIZES))})\\)`, "g");
const PLACE = /([A-Z][a-z]+ (?:Cafe|Co|Corner|Darbar|Express|House|Hub|Junction|Kitchen|Point)) (\d+)(?!\d)/g; // "Grill Cafe 59"
const nameOf = Object.fromEntries(Object.keys(HINDI_NAMES).map((name) => [name.toLowerCase(), name]));

// Returns a function for this text and for its beginnings (glow.js needs those). places: the restaurants of the list on the page.
export function spellerOf(text, places = []) {
  const isHindi = /[\u0900-\u097f]/.test(text);
  const known = {}; // "Grill Cafe" -> the numbers that we know of it
  for (const [, name, number] of [text, ...places].join("\n").matchAll(PLACE)) (known[name] ??= new Set()).add(number);
  return (part) => {
    const named = part.replace(PLACE, (all, name) => (known[name]?.size > 1 ? all : name));
    const spelled = isHindi
      ? named.replace(NAME, (name) => HINDI_NAMES[nameOf[name.toLowerCase()]]).replace(SIZE, (_, size) => HINDI_SIZES[size])
      : named.replace(/[A-Z][a-z]+/g, (word) => ENGLISH_WORDS[word] ?? word).replace(SIZE, "$1");
    return speakable(spelled, isHindi);
  };
}

export const spokenForm = (text, places) => spellerOf(text, places)(text);

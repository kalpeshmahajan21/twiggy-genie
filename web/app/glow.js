import { speakable } from "./voice.js";

// The card of the dish that Genie is naming glows. Our server sends which letters of the answer are about which dish:
// named is [{dish_id, from, to}]. So we never search for names in the text.

// text: the answer so far. more: the names in the part that comes now
export const addNamed = (named, text, more = []) => [...named, ...more.map((one) => ({ ...one, from: one.from + text.length, to: one.to + text.length }))];

// The dish that she is naming now, or null. share: how much of the text she has said, from 0 to 1.
// A card glows until the next name begins. The last one stops with its last letter.
export function dishNow(named, text, share) {
  const spoken = (letter) => speakable(text.slice(0, letter)).length; // "₹184" is longer when she says it
  const at = share * speakable(text).length;
  const newest = named.findLast((one) => spoken(one.from) < at);
  const isOver = newest === named.at(-1) && at >= spoken(newest?.to);
  return newest && !isOver ? newest.dish_id : null;
}

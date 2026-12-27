import { spellerOf } from "./spelling.js";

// The card of the dish that Genie is naming glows. Our server sends which letters of the answer are about which dish:
// named is [{dish_id, from, to}]. So we never search for names in the text.

// text: the answer so far. more: the names in the part that comes now
export const addNamed = (named, text, more = []) => [...named, ...more.map((one) => ({ ...one, from: one.from + text.length, to: one.to + text.length }))];

// The dish that she is naming now, or null. share: how much of the text she has said, from 0 to 1.
// A card glows until the next name begins. The last one stops with its last letter.
// places: the restaurants on the page, the same as for the voice.
export function dishNow(named, text, share, places) {
  const spell = spellerOf(text, places);
  const spoken = (letter) => spell(text.slice(0, letter)).length; // "₹184" and "Dosa (Large)" have another length when she says them
  const at = share * spell(text).length;
  const newest = named.findLast((one) => spoken(one.from) < at);
  const isOver = newest === named.at(-1) && at >= spoken(newest?.to);
  return newest && !isOver ? newest.dish_id : null;
}

// The model's answer comes in several parts, so the names of all parts count.
export const namedCards = (named) => [...new Set(named.map((one) => one.dish_id))];

// What the page shows while she speaks about these dishes: they are the first cards. The short list has one card for each kind of dish.
// If she names another size, the page shows all dishes instead.
export function cardsOnPage(list, ids) {
  const known = list ? ids.filter((id) => list.dishes.some((dish) => dish.dish_id === id)) : [];
  if (!known.length) return list;
  const isShort = list.kinds && known.every((id) => list.kinds.some((kind) => kind.dish_id === id));
  return { ...list, named: known, kinds: isShort ? list.kinds : undefined };
}

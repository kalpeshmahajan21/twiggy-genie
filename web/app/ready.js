// Sentences that never change. Their sounds are in public/said, so Genie says them at once and we pay for them only once.
import READY from "./ready_sentences.json" with { type: "json" };

export { READY };
const NAMES = Object.fromEntries(Object.entries(READY).map(([name, text]) => [text, name]));
export const readyName = (text) => NAMES[text];

// The first ready sentence of an answer, such as "Your order is placed!". The number of minutes after it is a normal sound.
export const readyStart = (text) => Object.values(READY).find((ready) => text === ready || text.startsWith(`${ready} `));

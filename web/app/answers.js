// What belongs to one answer of Genie. A line is {role, text}, and "dishes" and "bill" lines carry data for the photos.

// The found dishes that this text really mentions, at most 6. Else a card could show food that Genie does not talk about.
export function mentionedDishes(dishes, text) {
  const found = [];
  const names = [...new Set(dishes.map((dish) => dish.name))].sort((a, b) => b.length - a.length);
  for (const name of names) {
    if (!text.includes(name)) continue;
    const same = dishes.filter((dish) => dish.name === name);
    const here = same.filter((dish) => text.includes(dish.restaurant));
    found.push(...(here.length ? here : same.slice(0, 1)));
    text = text.replaceAll(name, " "); // so "Masala Dosa" is not found again inside "Mysore Masala Dosa"
  }
  const order = dishes.filter((dish) => found.includes(dish));
  return order.filter((dish, i) => order.findIndex((other) => other.dish_id === dish.dish_id) === i).slice(0, 6);
}

// Everything since the user's last message: {heard, text, dishes, bill, placed, refused}
export function lastTurn(lines) {
  const start = lines.findLastIndex((line) => line.role === "user");
  const turn = lines.slice(start + 1);
  const text = turn.filter((line) => ["assistant", "error"].includes(line.role)).map((line) => line.text).join("\n");
  const bill = turn.findLast((line) => line.role === "bill")?.bill ?? null;
  const steps = turn.filter((line) => line.role === "tool");
  return {
    heard: start < 0 ? "" : lines[start].text,
    text,
    bill,
    dishes: bill ? [] : mentionedDishes(turn.flatMap((line) => line.dishes ?? []), text),
    placed: steps.some((step) => step.name === "place_order" && step.state === "done"),
    refused: steps.at(-1)?.state === "refused",
  };
}

// The dishes to show under the answer at this place in the chat
export function dishesUnder(lines, index) {
  const start = lines.findLastIndex((line, i) => i < index && line.role === "user");
  const before = lines.slice(start + 1, index);
  if (before.some((line) => line.role === "bill")) return [];
  return mentionedDishes(before.flatMap((line) => line.dishes ?? []), lines[index].text);
}

// With a bill the card shows every number, so only the last sentence, the question, is written big.
export const shortAnswer = ({ text, bill }) => (bill ? text.trim().split("\n").at(-1) : text.trim());

// The big words of the voice screen. While Genie thinks they are only what she heard now, never an older sentence.
export function voiceWords(status, turn) {
  if (!status) return "Voice does not work in this browser. Please type your message.";
  if (status.problem) return status.problem;
  if (status.state === "thinking") return status.text && `“${status.text}”`;
  return shortAnswer(turn) || (status.state === "listening" ? "What are you craving?" : "");
}

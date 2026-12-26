// What belongs to one answer of Genie. A line is {role, text}, and a "dishes" line carries what the search found.

// The found dishes that this text really mentions, at most 6. Else a card could show food that Genie does not talk about.
export function mentionedDishes(dishes, text) {
  const found = [];
  const names = [...new Set(dishes.map((dish) => dish.name))].sort((a, b) => b.length - a.length);
  for (const name of names) {
    if (!text.includes(name)) continue;
    const same = dishes.filter((dish) => dish.name === name);
    // One restaurant can have the same name twice. The list begins with the one that Genie means.
    const here = same.filter((dish, i) => text.includes(dish.restaurant) && same.findIndex((other) => other.restaurant === dish.restaurant) === i);
    found.push(...(here.length ? here : same.slice(0, 1)));
    text = text.replaceAll(name, " "); // so "Masala Dosa" is not found again inside "Mysore Masala Dosa"
  }
  const order = dishes.filter((dish) => found.includes(dish));
  return order.filter((dish, i) => order.findIndex((other) => other.dish_id === dish.dish_id) === i).slice(0, 6);
}

// What happened since the user's last message: {placed, refused}
export function lastTurn(lines) {
  const steps = lines.slice(lines.findLastIndex((line) => line.role === "user") + 1).filter((line) => line.role === "tool");
  return { placed: steps.some((step) => step.name === "place_order" && step.state === "done"), refused: steps.at(-1)?.state === "refused" };
}

// The dishes to show under the answer at this place in the chat. Only a phone needs them: a laptop has the list next to the chat.
export function dishesUnder(lines, index) {
  const start = lines.findLastIndex((line, i) => i < index && line.role === "user");
  return mentionedDishes(lines.slice(start + 1, index).flatMap((line) => line.dishes ?? []), lines[index].text);
}

// The part of the answer that Genie has already said, in whole words. share is between 0 and 1.
export function wordsSaid(text, share) {
  if (share >= 1) return text;
  const end = Math.floor(text.length * share);
  return end ? text.slice(0, Math.max(0, text.lastIndexOf(" ", end))) : "";
}

import { rupees } from "./money.js";

const ORDERS = {
  top: (a, b) => b.rating - a.rating || a.price - b.price,
  low: (a, b) => a.rating - b.rating || a.price - b.price,
  price: (a, b) => a.price - b.price || b.rating - a.rating,
};
const BUTTON_TAGS = { top: "Best rated", low: "Lowest rated", price: "Lowest price" };

// budget is null to show every price. sort is null until the user presses a button: then the dishes that Genie names are the first ones,
// and the others stay in the order of our server.
export function arrange(dishes, sort, budget, named = []) {
  const place = (dish) => (named.includes(dish.dish_id) ? named.indexOf(dish.dish_id) : named.length);
  return dishes.filter((dish) => budget == null || dish.price <= budget).sort(sort ? ORDERS[sort] : (a, b) => place(a) - place(b));
}

// The tags on the cards, such as {dish_id: "Best rated and cheapest"}. The same rules as in dish_list.py.
export function tagsOf(dishes) {
  if (dishes.length < 2) return {};
  const winner = (order) => dishes.toSorted(order)[0].dish_id;
  const isSame = dishes.every((dish) => dish.eta_minutes === dishes[0].eta_minutes);
  const winners = { "best rated": winner(ORDERS.top), cheapest: winner(ORDERS.price), ...(isSame ? {} : { fastest: winner((a, b) => a.eta_minutes - b.eta_minutes || ORDERS.top(a, b)) }) };
  const tags = {};
  for (const [word, id] of Object.entries(winners)) (tags[id] ??= []).push(word);
  return Object.fromEntries(Object.entries(tags).map(([id, words]) => {
    const text = words.join(", ").replace(/, (\w+)$/, " and $1");
    return [id, text[0].toUpperCase() + text.slice(1)];
  }));
}

export const tagOf = (sort, budget) => BUTTON_TAGS[sort] + (budget == null ? "" : ` under ${rupees(budget)}`);

// "29 min, 3.2 km". km is from the user's location, or from the city centre without one.
export const awayLine = ({ eta_minutes, km }) => `${eta_minutes} min${km == null ? "" : `, ${km} km`}`;

const count = (number, one, many) => `${number} ${number === 1 ? one : many}`;

// "22 choices, 5 restaurants" of one dish, and "4 dishes, 85 choices from 5 restaurants" of the whole list
export const choicesLine = (kind) => `${count(kind.count, "choice", "choices")}, ${count(kind.places, "restaurant", "restaurants")}`;
export const kindsLine = ({ kinds, places }) =>
  `${count(kinds.length, "dish", "dishes")}, ${count(kinds.reduce((sum, kind) => sum + kind.count, 0), "choice", "choices")} from ${count(places, "restaurant", "restaurants")}`;

export const countLine = (dishes) =>
  `${count(dishes.length, "dish", "dishes")} from ${count(new Set(dishes.map((dish) => dish.restaurant)).size, "restaurant", "restaurants")}`;

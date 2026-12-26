import { rupees } from "./money.js";

const ORDERS = {
  top: (a, b) => b.rating - a.rating || a.price - b.price,
  low: (a, b) => a.rating - b.rating || a.price - b.price,
  price: (a, b) => a.price - b.price || b.rating - a.rating,
};
const TAGS = { top: "Best rated", low: "Lowest rated", price: "Lowest price" };

// budget is null to show every price.
export const arrange = (dishes, sort, budget) => dishes.filter((dish) => budget == null || dish.price <= budget).sort(ORDERS[sort]);

export const tagOf = (sort, budget) => TAGS[sort] + (budget == null ? "" : ` under ${rupees(budget)}`);

// "29 min, 3.2 km". km is from the user's location, or from the city centre without one.
export const awayLine = ({ eta_minutes, km }) => `${eta_minutes} min${km == null ? "" : `, ${km} km`}`;

const count = (number, one, many) => `${number} ${number === 1 ? one : many}`;

// "22 choices, 5 restaurants" of one dish, and "4 dishes, 85 choices from 5 restaurants" of the whole list
export const choicesLine = (kind) => `${count(kind.count, "choice", "choices")}, ${count(kind.places, "restaurant", "restaurants")}`;
export const kindsLine = ({ kinds, places }) =>
  `${count(kinds.length, "dish", "dishes")}, ${count(kinds.reduce((sum, kind) => sum + kind.count, 0), "choice", "choices")} from ${count(places, "restaurant", "restaurants")}`;

export const countLine = (dishes) =>
  `${count(dishes.length, "dish", "dishes")} from ${count(new Set(dishes.map((dish) => dish.restaurant)).size, "restaurant", "restaurants")}`;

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

export const countLine = (dishes) =>
  `${count(dishes.length, "dish", "dishes")} from ${count(new Set(dishes.map((dish) => dish.restaurant)).size, "restaurant", "restaurants")}`;

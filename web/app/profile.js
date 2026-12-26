// The profile choices, how a filled form becomes a profile, and what changed in it.
export const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
export const DIETS = { veg: "Vegetarian", jain: "Jain", eggetarian: "Eggetarian", nonveg: "Non-veg" };

// The only allergens we have data for. Anything else blocks every dish.
const ALLERGENS = {
  dairy: "Dairy", egg: "Egg", fish: "Fish", gluten: "Gluten",
  peanut: "Peanut", shellfish: "Shellfish", soy: "Soy", tree_nut: "Tree nuts",
};

// The eight we can check, plus any other allergy already saved. So saving the form never drops one silently.
export function allergenChoices(saved) {
  const others = saved.filter((allergen) => !(allergen in ALLERGENS)).map((allergen) =>
    [allergen, `${allergen.replaceAll("_", " ")} (we cannot check this, so every dish is blocked)`]);
  return { ...ALLERGENS, ...Object.fromEntries(others) };
}

// An empty text deletes what was saved.
const OPTIONAL_TEXTS = ["name", "nickname", "address_line2", "pincode", "comfort_food"];

export function readProfile(data) {
  const budget = data.get("budget");
  const texts = OPTIONAL_TEXTS.filter((field) => data.has(field)).map((field) => [field, data.get(field).trim() || null]);
  const limit = data.get("wallet_limit");
  const wallet = data.has("wallet_limit") ? { wallet_limit: limit ? Number(limit) : null } : {};
  return {
    diet: data.get("diet"),
    city: data.get("city"),
    address: data.get("address"),
    allergens: data.getAll("allergens"),
    budget: budget ? Number(budget) : null,
    ...Object.fromEntries(texts),
    ...wallet,
  };
}

// Only the fields that are not what we saved. The order of the allergies does not matter.
export function changedFields(saved, now) {
  const asText = (value) => JSON.stringify(Array.isArray(value) ? [...value].sort() : value ?? null);
  return Object.fromEntries(Object.entries(now).filter(([field, value]) => asText(value) !== asText(saved[field])));
}

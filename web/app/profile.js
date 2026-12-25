// The profile choices and how a filled form becomes a profile. Used by sign-up and by the profile page.
export const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
export const DIETS = { veg: "Vegetarian", jain: "Jain", eggetarian: "Eggetarian", nonveg: "Non-vegetarian" };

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

export function readProfile(data) {
  const budget = data.get("budget");
  const comfortFood = data.has("comfort_food") ? { comfort_food: data.get("comfort_food").trim() || null } : {};
  const limit = data.get("wallet_limit");
  const wallet = data.has("wallet_limit") ? { wallet_limit: limit ? Number(limit) : null } : {};
  return {
    diet: data.get("diet"),
    city: data.get("city"),
    address: data.get("address"),
    allergens: data.getAll("allergens"),
    budget: budget ? Number(budget) : null,
    ...comfortFood,
    ...wallet,
  };
}

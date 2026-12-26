const QUESTIONS = {
  breakfast: "What’s for breakfast?", lunch: "What’s for lunch?", snacks: "What’s for snacks?", dinner: "What’s for dinner?",
  "late night": "Late-night hunger?",
};

// [first line, second line]. The meal comes from the server, by the clock in India.
export const greeting = (name, meal) => [name ? `Welcome, ${name}.` : "Welcome.", QUESTIONS[meal] ?? "What are you craving?"];

// The title must be true: the distance that was really used, or the city.
export const titleOf = (what, city, km) => (km == null ? `Top ${what} in ${city}` : `Top ${what} within ${km} km`);

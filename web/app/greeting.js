const QUESTIONS = {
  breakfast: "What’s for breakfast?", lunch: "What’s for lunch?", snacks: "What’s for snacks?", dinner: "What’s for dinner?",
  "late night": "Late-night hunger?",
};

// [first line, second line]. The meal comes from the server, by the clock in India.
export const greeting = (name, meal) => [name ? `Welcome, ${name}.` : "Welcome.", QUESTIONS[meal] ?? "What are you craving?"];

const MEALS = { breakfast: "Breakfast", lunch: "Lunch", snacks: "Snacks", dinner: "Dinner" };

// What Genie says after "Hey Genie".
export const wakeGreeting = (name, meal) => `Hi${name ? ` ${name}` : ""}! ${MEALS[meal] ? `${MEALS[meal]} में क्या` : "क्या"} मँगाएँ?`;

// The title must be true: the distance that was really used, or the city.
export const titleOf = (what, city, km) => (km == null ? `Top ${what} in ${city}` : `Top ${what} within ${km} km`);

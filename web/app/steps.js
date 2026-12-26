// "Create account", one question at a time. The answers stay in the memory of the page until the last step sends them all.
export const STEPS = ["email", "password", "city", "address", "diet", "name"];
const FIELDS = {
  email: ["email"],
  password: ["password"],
  city: ["city"],
  address: ["address", "address_line2", "pincode"],
  diet: ["diet"],
  name: ["name", "nickname"],
};

export const STATES = { Bengaluru: "Karnataka", Chennai: "Tamil Nadu", Delhi: "Delhi", Hyderabad: "Telangana", Mumbai: "Maharashtra", Pune: "Maharashtra" };
export const PIN = "[1-9][0-9]{5}"; // 6 digits, the first is not 0. Our server checks it again

// How many of the 8 pieces on Genie's belly are full. step begins at 0
export const slicesFor = (step) => Math.round(((step + 1) / STEPS.length) * 8);

// The answers of one step, also of a step that is not finished
export function readStep(step, data) {
  const answers = Object.fromEntries(FIELDS[step].map((field) => [field, data.get(field)]));
  if (step === "email") answers.email = answers.email.trim();
  if (step === "diet") answers.allergens = data.getAll("allergens");
  return answers;
}

// "Kalpesh" from "kalpesh.m@...". Without a dot or a line in the email we would only guess, so then it is empty.
export function firstNameFrom(email) {
  const [, first] = email.match(/^([a-z]{3,})\d*[._-][^@]*@/i) ?? [];
  return first ? first[0].toUpperCase() + first.slice(1).toLowerCase() : "";
}

// What Genie calls the user. It is text from a user, so we only ever show it as text.
export const callName = (profile) => profile?.nickname || profile?.name || "";

export const passwordHint = (password) => {
  const missing = 8 - password.length;
  if (!password) return "At least 8 characters";
  return missing > 0 ? `${missing} more ${missing === 1 ? "character" : "characters"}` : "Good, 8 or more characters";
};

// We check only at the end if an email is taken. An earlier check would tell anybody which emails have an account.
export const pageForError = (problem) => (problem.code === "email_taken" ? 0 : STEPS.length - 1);

export const toSignup = (answers) => ({ ...answers, address_line2: answers.address_line2?.trim() || null, nickname: answers.nickname?.trim() || null });

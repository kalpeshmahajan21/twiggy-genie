// Create account, one question at a time
import assert from "node:assert/strict";
import { test } from "node:test";
import { callName, firstNameFrom, PIN, pageForError, passwordHint, readStep, slicesFor, STATES, STEPS, toSignup } from "../app/steps.js";
import { CITIES } from "../app/profile.js";

const form = (values) => {
  const data = new FormData();
  for (const [name, value] of Object.entries(values)) for (const one of [value].flat()) data.append(name, one);
  return data;
};

test("six questions in this order", () => {
  assert.deepEqual(STEPS, ["email", "password", "city", "address", "diet", "name"]);
  assert.deepEqual(STEPS.map((_, i) => slicesFor(i)), [1, 3, 4, 5, 7, 8]); // the slice on her belly fills
});

test("each step reads only its own answers, and allergies can be none", () => {
  assert.deepEqual(readStep("email", form({ email: " a@b.co " })), { email: "a@b.co" });
  assert.deepEqual(readStep("password", form({ password: " secret 12 " })), { password: " secret 12 " });
  assert.deepEqual(readStep("diet", form({ diet: "jain" })), { diet: "jain", allergens: [] });
  assert.deepEqual(readStep("diet", form({ diet: "veg", allergens: ["egg", "soy"] })), { diet: "veg", allergens: ["egg", "soy"] });
  assert.deepEqual(readStep("address", form({ address: "Flat 12", address_line2: "", pincode: "411005" })), { address: "Flat 12", address_line2: "", pincode: "411005" });
  assert.deepEqual(readStep("diet", form({})), { diet: null, allergens: [] }); // "Back" before anything was chosen
});

test("the first name is suggested only from an email with a separate first part", () => {
  const names = { "kalpesh.m@example.com": "Kalpesh", "priya_shah@x.in": "Priya", "anna-lena@x.in": "Anna", "kalpesh@example.com": "", "kalpeshm99@x.in": "", "k.m@x.in": "", "12.34@x.in": "", "info2.sales@x.in": "Info", "": "" };
  for (const [email, name] of Object.entries(names)) assert.equal(firstNameFrom(email), name, email);
});

test("the nickname wins over the name", () => {
  assert.equal(callName({ name: "Kalpesh", nickname: "KP" }), "KP");
  assert.equal(callName({ name: "Kalpesh", nickname: null }), "Kalpesh");
  assert.equal(callName({ name: null, nickname: null }), "");
  assert.equal(callName(undefined), "");
});

test("a taken email goes back to the first step, everything else stays where it is", () => {
  assert.equal(pageForError({ code: "email_taken" }), 0);
  assert.equal(pageForError({ code: "unknown_city" }), 5);
  assert.equal(pageForError({}), 5);
});

test("the password hint counts", () => {
  assert.deepEqual([passwordHint(""), passwordHint("1234567"), passwordHint("12345678")], ["At least 8 characters", "1 more character", "Good, 8 or more characters"]);
});

test("every city has its state, and the PIN has 6 digits and no 0 at the start", () => {
  assert.deepEqual(Object.keys(STATES).sort(), [...CITIES].sort());
  const pin = new RegExp(`^(?:${PIN})$`);
  assert.deepEqual(["411005", "011005", "41100", "4110055", "41100a"].map((text) => pin.test(text)), [true, false, false, false, false]);
});

test("nothing optional is sent as an empty text", () => {
  const answers = { email: "a@b.co", password: "12345678", city: "Pune", address: "Flat 12", address_line2: " ", pincode: "411005", diet: "veg", allergens: [], name: "Kalpesh", nickname: "" };
  assert.deepEqual(toSignup(answers), { ...answers, address_line2: null, nickname: null });
});

"use client";

import { useState } from "react";
import { call, saveToken } from "./api";

const CITIES = ["Bengaluru", "Chennai", "Delhi", "Hyderabad", "Mumbai", "Pune"];
const DIETS = { veg: "Vegetarian", jain: "Jain", eggetarian: "Eggetarian", nonveg: "Non-vegetarian" };

export default function Login({ onLogIn }) {
  const [isNew, setIsNew] = useState(false);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const form = Object.fromEntries(new FormData(event.target));
    if (isNew) {
      form.allergens = form.allergens.split(",").map((word) => word.trim()).filter(Boolean);
      form.budget = form.budget ? Number(form.budget) : null;
    }
    setError("");
    setSending(true);
    try {
      const { token } = await call(isNew ? "/api/auth/signup" : "/api/auth/login", "POST", form);
      saveToken(token);
      onLogIn();
    } catch (problem) {
      setError(problem.message);
      setSending(false);
    }
  }

  return (
    <main className="login">
      <h1>CraveGenie</h1>
      <p>The AI ordering assistant for Twiggy</p>
      <form onSubmit={submit}>
        <label>Email <input name="email" type="email" autoComplete="email" required /></label>
        <label>
          Password
          <input name="password" type="password" minLength={isNew ? 8 : 1} required
            autoComplete={isNew ? "new-password" : "current-password"} />
        </label>
        {isNew && (
          <>
            <label>
              City
              <select name="city">{CITIES.map((city) => <option key={city}>{city}</option>)}</select>
            </label>
            <label>Delivery address <input name="address" required maxLength={300} /></label>
            <label>
              Diet
              <select name="diet">
                {Object.entries(DIETS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
              </select>
            </label>
            <label>Allergies, separated by commas <input name="allergens" placeholder="peanut, dairy" /></label>
            <label>Usual budget in Rs (optional) <input name="budget" type="number" min="1" /></label>
          </>
        )}
        {error && <p role="alert" className="error">{error}</p>}
        <button disabled={sending}>{isNew ? "Sign up" : "Log in"}</button>
      </form>
      <button className="link" onClick={() => { setIsNew(!isNew); setError(""); }}>
        {isNew ? "I already have an account" : "Create an account"}
      </button>
    </main>
  );
}

"use client";

import { useState } from "react";
import { call, saveToken } from "./api";
import { Logo } from "./genie";
import { readProfile } from "./profile";
import ProfileFields from "./profile_fields";

export default function Login({ onLogIn }) {
  const [isNew, setIsNew] = useState(false);
  const [error, setError] = useState("");
  const [sending, setSending] = useState(false);

  async function submit(event) {
    event.preventDefault();
    const data = new FormData(event.target);
    const form = { email: data.get("email"), password: data.get("password") };
    if (isNew) Object.assign(form, readProfile(data));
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

  async function tryDemo(path) {
    setError("");
    setSending(true);
    try {
      saveToken((await call(path, "POST")).token);
      onLogIn();
    } catch (problem) {
      setError(problem.message);
      setSending(false);
    }
  }

  return (
    <main className="login">
      <h1 className="brand"><Logo size={40} />CraveGenie</h1>
      <p>The AI ordering assistant for Twiggy</p>
      <button className="main" onClick={() => tryDemo("/api/auth/demo")} disabled={sending}>Try the demo</button>
      <p>No account needed. Every click makes a new private user in Bengaluru.</p>
      <button onClick={() => tryDemo("/api/auth/demo?regular=true")} disabled={sending}>Try as a regular customer</button>
      <p>The same, with 30 days of sample history: made-up orders that show what Genie learns. Open Profile to see it.</p>
      <form onSubmit={submit}>
        <label>Email <input name="email" type="email" autoComplete="email" required /></label>
        <label>
          Password
          <input name="password" type="password" minLength={isNew ? 8 : 1} required
            autoComplete={isNew ? "new-password" : "current-password"} />
        </label>
        {isNew && <ProfileFields />}
        {error && <p role="alert" className="error">{error}</p>}
        <button disabled={sending}>{isNew ? "Sign up" : "Log in"}</button>
      </form>
      <button className="link" onClick={() => { setIsNew(!isNew); setError(""); }}>
        {isNew ? "I already have an account" : "Create an account"}
      </button>
    </main>
  );
}

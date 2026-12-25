"use client";
import { balanceLine } from "./wallet";

import { useEffect, useState } from "react";
import { call } from "./api";
import { readProfile } from "./profile";
import ProfileFields from "./profile_fields";

export default function ProfilePage({ onClose, onLogOut }) {
  const [profile, setProfile] = useState(null);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    call("/api/me").then(setProfile).catch(showProblem);
  }, []);

  function showProblem(problem) {
    if (problem.status === 401) onLogOut();
    else setError(problem.message);
  }

  function submit(event) {
    event.preventDefault();
    save(readProfile(new FormData(event.target)), "Saved. Your next order will use this.");
  }

  async function save(changes, done) {
    setMessage("");
    setError("");
    setSaving(true);
    try {
      const saved = await call("/api/me", "PATCH", changes);
      setProfile((old) => ({ ...old, comfort_food: saved.comfort_food })); // shows exactly what we kept
      setMessage(done);
    } catch (problem) {
      showProblem(problem);
    }
    setSaving(false);
  }

  return (
    <main className="login">
      <h1>Your profile</h1>
      {profile && (
        <form onSubmit={submit}>
          <ProfileFields profile={profile} />
          <label>
            Comfort food (optional)
            {/* the key makes the field show the new value after saving */}
            <input key={profile.comfort_food} name="comfort_food" defaultValue={profile.comfort_food ?? ""} maxLength={100} />
          </label>
          <p>When your mood is off, CraveGenie offers this first. Your profile keeps only the food, never your mood.</p>
          {profile.comfort_food && (
            <button type="button" className="link" disabled={saving} onClick={() => save({ comfort_food: null }, "Comfort food deleted.")}>
              Delete comfort food
            </button>
          )}
          <button disabled={saving}>Save</button>
        </form>
      )}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      <button className="link" onClick={onClose}>Back to the chat</button>
    </main>
  );
}

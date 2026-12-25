"use client";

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

  async function submit(event) {
    event.preventDefault();
    const changes = readProfile(new FormData(event.target));
    setMessage("");
    setError("");
    setSaving(true);
    try {
      await call("/api/me", "PATCH", changes);
      setMessage("Saved. Your next order will use this.");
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
          <button disabled={saving}>Save</button>
        </form>
      )}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      <button className="link" onClick={onClose}>Back to the chat</button>
    </main>
  );
}

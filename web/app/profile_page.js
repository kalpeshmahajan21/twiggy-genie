"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { call } from "./api";
import Learned from "./learned_list";
import LocationBox from "./location_box";
import { readProfile } from "./profile";
import ProfileFields from "./profile_fields";
import { balanceLine } from "./wallet";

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

  // After "Use my location" or its delete button
  async function showPlace() {
    try {
      const { city, address, located } = await call("/api/me");
      setProfile((old) => ({ ...old, city, address, located, place: `${city} ${address}` }));
    } catch (problem) {
      showProblem(problem);
    }
  }

  function submit(event) {
    event.preventDefault();
    save(readProfile(new FormData(event.target)), "Saved. Your next order will use this.");
  }

  function save(changes, done) {
    return change(() => call("/api/me", "PATCH", changes), done);
  }

  function addDemoMoney() {
    return change(() => call("/api/wallet/fill", "POST"), "Demo money added.");
  }

  async function change(send, done) {
    setMessage("");
    setError("");
    setSaving(true);
    try {
      const { comfort_food, wallet_limit, wallet_balance, located } = await send();
      setProfile((old) => ({ ...old, comfort_food, wallet_limit, wallet_balance, located })); // shows exactly what we kept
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
          {/* a new location can change the city and the address, and the key makes the fields show it */}
          <ProfileFields key={profile.place} profile={profile} />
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
          <label>
            Demo wallet limit in Rs (empty means off)
            <input key={profile.wallet_limit} name="wallet_limit" type="number" min="1" max="100000" defaultValue={profile.wallet_limit ?? ""} />
          </label>
          <p>{balanceLine(profile)}</p>
          {profile.wallet_limit && (
            <button type="button" className="link" disabled={saving} onClick={addDemoMoney}>
              Add demo money
            </button>
          )}
          <button disabled={saving}>Save</button>
        </form>
      )}
      {profile && <LocationBox located={profile.located} onChange={showPlace} />}
      {profile && <Learned onProblem={showProblem} />}
      {message && <p role="status">{message}</p>}
      {error && <p role="alert" className="error">{error}</p>}
      <p><Link href="/why">Why Engine: why dishes were left out</Link></p>
      <p><Link href="/soon">Coming soon: what we want to build next</Link></p>
      <button className="link" onClick={onClose}>Back to the home page</button>
      <button className="link" onClick={onLogOut}>Log out</button>
    </main>
  );
}

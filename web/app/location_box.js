"use client";

import { useState } from "react";
import { call } from "./api";
import { findPlace } from "./location";

// Says why, and asks the browser only after a press. onChange: the place on the server is new or gone.
export default function LocationBox({ located, onChange }) {
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(work) {
    setMessage("");
    setBusy(true);
    try {
      setMessage(await work());
      await onChange();
    } catch (problem) {
      setMessage(problem.message);
    }
    setBusy(false);
  }

  async function share() {
    const place = await findPlace(navigator.geolocation);
    return (await call("/api/me/location", "PUT", place)).message;
  }

  async function remove() {
    await call("/api/me/location", "DELETE");
    return "Location deleted. We use the centre of your city again.";
  }

  return (
    <section aria-label="Location">
      <h2>Your location</h2>
      <p>
        Optional. We use it only to find the nearest restaurants and to show the distance and delivery time.
        We keep it rounded to about 100 metres and never give it to an AI model.
      </p>
      <button type="button" disabled={busy} onClick={() => run(share)}>{located ? "Update my location" : "Use my location"}</button>
      {located && <button type="button" className="link" disabled={busy} onClick={() => run(remove)}>Delete my location</button>}
      {busy && <p>One moment...</p>}
      {message && <p role="status">{message}</p>}
    </section>
  );
}

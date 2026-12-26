"use client";

import { useState } from "react";
import { call } from "./api";
import { FieldIcon } from "./line_drawings";
import { shareLocation } from "./share_location";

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

  const share = async () => (await shareLocation()).message;

  async function remove() {
    await call("/api/me/location", "DELETE");
    return "Location deleted. We use the centre of your city again.";
  }

  return (
    <div className="location" role="group" aria-label="Your location">
      <button type="button" className="wide" disabled={busy} onClick={() => run(share)}><FieldIcon name="pin" />{located ? "Update my location" : "Use my location"}</button>
      {located && <button type="button" className="link" disabled={busy} onClick={() => run(remove)}>Delete my location</button>}
      <p>
        Optional. We use it only to find the nearest restaurants and to show the distance and delivery time.
        We keep it rounded to about 100 metres and never give it to an AI model.
      </p>
      {busy && <p>One moment...</p>}
      {message && <p role="status">{message}</p>}
    </div>
  );
}

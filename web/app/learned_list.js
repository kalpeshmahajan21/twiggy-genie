"use client";

import { useEffect, useState } from "react";
import { call } from "./api";
import { factLine, forgetPath } from "./learned";

// "What Genie learned" in the profile: every line with its reason, a delete button, and one switch for all of it.
export default function Learned({ onProblem }) {
  const [learned, setLearned] = useState(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    call("/api/me/learned").then(setLearned).catch(onProblem);
  }, []);

  async function run(work) {
    setBusy(true);
    try {
      await work();
      setLearned(await call("/api/me/learned"));
    } catch (problem) {
      onProblem(problem);
    }
    setBusy(false);
  }

  if (!learned) return null;
  return (
    <section aria-label="What Genie learned">
      <h2>What Genie learned</h2>
      <p>
        Only from your orders, never from your messages. Orders that Genie picked and cancelled orders do not count.
        Nothing becomes your usual before you say yes.
      </p>
      {learned.on && learned.facts.length === 0 && <p>Nothing yet. It takes 10 orders within 30 days.</p>}
      <ul>
        {learned.facts.map((fact) => (
          <li key={fact.key}>
            {factLine(fact)}
            <button type="button" className="link" disabled={busy} aria-label={`Delete ${fact.text}`}
              onClick={() => run(() => call(forgetPath(fact.key), "DELETE"))}>Delete</button>
          </li>
        ))}
      </ul>
      <button type="button" disabled={busy} onClick={() => run(() => call("/api/me", "PATCH", { learning: !learned.on }))}>
        {learned.on ? "Turn learning off" : "Turn learning on"}
      </button>
    </section>
  );
}

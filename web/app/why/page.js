"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { call } from "../api";

const REASONS = {
  price: "Over the price limit",
  allergen: "Contains the user's allergen, or we do not know",
  diet: "Does not fit the diet",
  closed: "The restaurant was closed",
  eta: "Delivery would take too long",
  spice: "Wrong spice level",
  rating: "Restaurant rating too low",
};

export default function WhyPage() {
  const [totals, setTotals] = useState(null);
  const [problem, setProblem] = useState("");

  useEffect(() => {
    call("/api/insights").then(setTotals).catch((error) => setProblem(error.message));
  }, []);

  const show = (number) => number ?? `fewer than ${totals.smallest_group}`;

  return (
    <main className="why">
      <Link href="/">Back to the home page</Link>
      <h1>Why Engine: why were dishes left out?</h1>
      <p><strong>Simulated data.</strong> These searches come from tests and demo users, not from real customers.</p>
      {problem && <p className="error" role="alert">{problem}</p>}
      {!totals && !problem && <p>Loading...</p>}
      {totals && (
        <>
          <p>
            Last {totals.days} days: {show(totals.searches)} searches. Nothing was found in {show(totals.nothing_found)} of them.
          </p>
          <table>
            <caption>Reasons</caption>
            <thead><tr><th>Reason</th><th>Searches</th><th>Dishes left out</th></tr></thead>
            <tbody>
              {totals.reasons.map((row) => (
                <tr key={row.reason}><td>{REASONS[row.reason] || row.reason}</td><td>{row.searches}</td><td>{row.dishes}</td></tr>
              ))}
            </tbody>
          </table>
          <table>
            <caption>Cities</caption>
            <thead><tr><th>City</th><th>Searches</th><th>Nothing found</th></tr></thead>
            <tbody>
              {totals.cities.map((row) => (
                <tr key={row.city}><td>{row.city}</td><td>{row.searches}</td><td>{show(row.nothing_found)}</td></tr>
              ))}
            </tbody>
          </table>
          <p>
            One dish can have more than one reason. We never save who searched or what they typed, and groups with fewer
            than {totals.smallest_group} searches are hidden.
          </p>
        </>
      )}
    </main>
  );
}

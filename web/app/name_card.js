import { useEffect, useState } from "react";
import { call } from "./api";
import { asksForName, markNameAsked } from "./ask_name";

// "What should Genie call you?" on the home page, once. onSaved gets the new profile.
export default function NameCard({ profile, onSaved }) {
  const [open, setOpen] = useState(false);
  const [problem, setProblem] = useState("");
  useEffect(() => { setOpen(asksForName(profile)); }, [profile]);
  if (!open) return null;

  function close() {
    markNameAsked();
    setOpen(false);
  }
  async function save(event) {
    event.preventDefault();
    const nickname = new FormData(event.target).get("nickname").trim();
    if (!nickname) return setProblem("Please type a name, or press Not now.");
    try {
      onSaved(await call("/api/me", "PATCH", { nickname }));
      close();
    } catch (error) {
      setProblem(error.message);
    }
  }
  return (
    <form className="ask-name" onSubmit={save}>
      <label htmlFor="call-me"><b>What should Genie call you?</b></label>
      <span>
        <input id="call-me" name="nickname" maxLength={30} autoComplete="given-name" />
        <button>Save</button>
        <button type="button" onClick={close}>Not now</button>
      </span>
      {problem && <p role="alert">{problem}</p>}
    </form>
  );
}

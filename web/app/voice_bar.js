import { LANGUAGES } from "./voice";

const STATES = { off: "", listening: "Listening...", thinking: "Thinking...", speaking: "Speaking..." };

// The microphone button, the language switch, and what was heard. `status` is null if the browser has no voice.
export default function VoiceBar({ status, language, busy, onToggle, onLanguage }) {
  if (!status) return <p className="voice">Voice needs Chrome or Edge. Typing works here.</p>;
  const on = status.state !== "off";
  return (
    <div className="voice">
      <button type="button" onClick={onToggle} disabled={busy && !on} aria-pressed={on}>{on ? "Stop voice" : "Speak"}</button>
      <select aria-label="Voice language" value={language} onChange={(event) => onLanguage(event.target.value)}>
        {Object.entries(LANGUAGES).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
      </select>
      <span role="status">{STATES[status.state]} {status.text}</span>
      {status.problem && <span className="error">{status.problem}</span>}
    </div>
  );
}

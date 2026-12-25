const STATES = { off: "", listening: "Listening... speak in any language.", thinking: "Thinking...", speaking: "Speaking..." };

// The microphone button and what was heard. `status` is null if the browser has no microphone support.
export default function VoiceBar({ status, busy, onToggle }) {
  if (!status) return <p className="voice">Voice does not work in this browser. Typing works.</p>;
  const on = status.state !== "off";
  return (
    <div className="voice">
      <button type="button" onClick={onToggle} disabled={busy && !on} aria-pressed={on}>{on ? "Stop voice" : "Speak"}</button>
      <span role="status">{STATES[status.state]} {status.text}</span>
      {on && status.backup && <span>Using the browser's own speech recognition.</span>}
      {status.problem && <span className="error">{status.problem}</span>}
    </div>
  );
}

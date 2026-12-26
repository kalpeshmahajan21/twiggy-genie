"use client";

import { useEffect, useRef } from "react";
import { shortAnswer } from "./answers";
import { BillCard, DishCards } from "./cards";
import Genie, { Slice } from "./genie";
import { Keyboard, Mic } from "./icons";
import { pieceSizes } from "./voice_level";

const LABELS = { off: "", listening: "Listening", thinking: "Thinking", speaking: "Speaking" };
const HINTS = { off: "Tap to speak", listening: "Speak now", thinking: "One moment", speaking: "Talk to interrupt" };
const MOODS = { off: "rest", listening: "listen", thinking: "think", speaking: "speak" };

// The full screen for talking. status comes from voice.js, turn is what was said and answered since the screen opened,
// level.current is the loudness from 0 to 1, and from is the point where the circle starts.
export default function VoiceMode({ open, from, status, level, turn, busy, hasAllergy, onSpeak, onClose, onType, onSend }) {
  const screen = useRef(null);
  const closeButton = useRef(null);
  const state = status?.state ?? "off";

  useEffect(() => {
    if (!open) return;
    closeButton.current.focus();
    const onKey = (event) => { if (event.key === "Escape") onClose(); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  // Moves the light and the slice. It writes CSS variables 60 times a second, so React does not draw anything again.
  useEffect(() => {
    if (!open || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    let shown = 0.2;
    let frame = requestAnimationFrame(draw);
    function draw(milliseconds) {
      const time = milliseconds / 1000;
      const wanted = state === "thinking" ? 0.16 + 0.05 * Math.sin(time * 3) : state === "off" ? 0.1 : level.current;
      shown += (wanted - shown) * 0.25;
      const { style } = screen.current;
      style.setProperty("--level", shown.toFixed(3));
      style.setProperty("--talking", shown > 0.42 ? 1 : 0);
      const sizes = state === "listening" || state === "speaking" ? pieceSizes(shown, time) : Array(8).fill(1);
      sizes.forEach((size, i) => style.setProperty(`--a${i}`, size.toFixed(3)));
      frame = requestAnimationFrame(draw);
    }
    return () => cancelAnimationFrame(frame);
  }, [open, state]);

  const answer = shortAnswer(turn);
  const problem = status ? status.problem : "Voice does not work in this browser. Please type your message.";
  const words = problem || (state === "thinking" ? turn.heard && `“${turn.heard}”` : answer) || (state === "listening" ? "What are you craving?" : "");
  const mood = turn.placed && state !== "thinking" ? "done" : MOODS[state];
  const showCard = state !== "thinking" && !problem;
  return (
    <div ref={screen} className={`voice ${open ? "on" : ""} ${state}`} style={{ "--x": `${from.x}px`, "--y": `${from.y}px` }} role="dialog" aria-modal="true" aria-label="Talk to Genie">
      <i className="glow sky" /><i className="glow cloud" /><i className="glow lemon" />
      <div className="voice-head"><b>Genie</b><button ref={closeButton} onClick={onClose}>Close</button></div>
      <div className="voice-body">
        <Genie mood={mood} />
        <p className="grey" role="status">{LABELS[state]}{status?.backup && state !== "off" && " with the browser’s own speech recognition"}</p>
        <p className={`words ${words.length > 60 ? "long" : ""}`} aria-live="polite">{words}</p>
        {problem && <button className="type-instead" onClick={onType}>Type instead</button>}
        {showCard && turn.bill && <BillCard bill={turn.bill} warning={turn.bill.budget_warning} hasAllergy={hasAllergy} />}
        {showCard && <DishCards dishes={turn.dishes} hasAllergy={hasAllergy} busy={busy} onChoose={onSend} />}
      </div>
      <div className="voice-foot">
        <div className="bar">
          <button className="round plain" onClick={onType} aria-label="Type instead"><Keyboard /></button>
          <span>{HINTS[state]}</span>
          {state === "off"
            ? <button className="round" onClick={onSpeak} disabled={busy || !status} aria-label="Speak again"><Mic /></button>
            : (
              <button className="round plain" onClick={onClose} aria-label="Stop voice">
                <svg width="50" height="50" viewBox="-50 -50 100 100" aria-hidden="true">
                  <Slice r={48} /><circle r="17" fill="#17181a" />
                  <path d="M-6,-6L6,6M6,-6L-6,6" stroke="#fff" strokeWidth="4" strokeLinecap="round" />
                </svg>
              </button>
            )}
        </div>
      </div>
    </div>
  );
}

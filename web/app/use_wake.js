import { useEffect, useRef, useState } from "react";
import { createWake } from "./wake";

const SAVED = "cravegenie_wake";

// The switch for "Hey Genie". quiet: the voice is on or Genie is busy, so nobody listens for the words now.
// Returns {can, on, ready, heard, listening, toggle}. can: this browser is able to do it.
// ready: the microphone is really open. heard: true for a moment after her name.
export function useWake({ quiet, onWake, onProblem }) {
  const [ready, setReady] = useState(false);
  const [heard, setHeard] = useState(false);
  const [can, setCan] = useState(false);
  const [on, setOn] = useState(false);
  const [visible, setVisible] = useState(true);
  const wake = useRef(null);
  const now = useRef({});
  useEffect(() => { now.current = { onWake, onProblem }; });

  function turn(next) {
    setOn(next);
    localStorage.setItem(SAVED, next ? "on" : "off");
  }

  useEffect(() => {
    const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!Recognition || navigator.brave) return; // Brave has the class, but it never answers
    wake.current = createWake({
      Recognition,
      onWake: (text) => now.current.onWake(text),
      onReady: setReady,
      onHeard: () => { setHeard(true); setTimeout(() => setHeard(false), 900); },
      onProblem: (text) => { turn(false); now.current.onProblem(text); },
    });
    setCan(true);
    setOn(localStorage.getItem(SAVED) === "on");
    const look = () => setVisible(!document.hidden); // behind another tab she does not listen
    document.addEventListener("visibilitychange", look);
    look();
    return () => {
      document.removeEventListener("visibilitychange", look);
      wake.current.stop();
    };
  }, []);

  const listening = can && on && visible && !quiet;
  useEffect(() => {
    if (listening) wake.current.start();
    else wake.current?.stop();
  }, [listening]);

  return { can, on, ready, heard, listening, toggle: () => turn(!on) };
}

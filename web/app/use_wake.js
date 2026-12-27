import { useEffect, useRef, useState } from "react";
import { createWake } from "./wake";

const SAVED = "cravegenie_wake";

const recognition = () => (navigator.brave ? null : window.SpeechRecognition || window.webkitSpeechRecognition); // Brave has the class, but it never answers
const isPhone = () => /android|iphone|ipad|mobile/i.test(navigator.userAgent);

// The state of the switch. The chat and the profile show the same one.
export function useWakeSwitch() {
  const [can, setCan] = useState(false);
  const [on, setOn] = useState(false);
  useEffect(() => {
    setCan(Boolean(recognition()));
    setOn(localStorage.getItem(SAVED) === "on");
  }, []);
  function turn(next) {
    setOn(next);
    localStorage.setItem(SAVED, next ? "on" : "off");
  }
  return { can, on, turn };
}

// Listens for "Hey Genie". quiet: the voice is on or Genie is busy, so nobody listens for the words now.
// Returns {can, on, ready, heard, asleep, listening, toggle}. can: this browser is able to do it.
// ready: the microphone is really open. heard: true for a moment after her name. asleep: nobody called her for a long time on a phone.
export function useWake({ quiet, onWake, onProblem }) {
  const { can, on, turn } = useWakeSwitch();
  const [ready, setReady] = useState(false);
  const [heard, setHeard] = useState(false);
  const [asleep, setAsleep] = useState(false);
  const [visible, setVisible] = useState(true);
  const wake = useRef(null);
  const now = useRef({});
  useEffect(() => { now.current = { onWake, onProblem }; });

  useEffect(() => {
    if (!recognition()) return;
    wake.current = createWake({
      Recognition: recognition(),
      isPhone: isPhone(),
      onWake: (text) => now.current.onWake(text),
      onReady: setReady,
      onSleep: () => setAsleep(true),
      onHeard: () => { setHeard(true); setTimeout(() => setHeard(false), 900); },
      onProblem: (text) => { turn(false); now.current.onProblem(text); },
    });
    const look = () => setVisible(!document.hidden); // behind another tab she does not listen
    document.addEventListener("visibilitychange", look);
    look();
    return () => {
      document.removeEventListener("visibilitychange", look);
      wake.current.stop();
    };
  }, []);

  useEffect(() => { if (quiet || !on) setAsleep(false); }, [quiet, on]); // somebody talks with her again
  const listening = can && on && visible && !quiet && !asleep;
  useEffect(() => {
    if (listening) wake.current.start();
    else wake.current?.stop();
  }, [listening]);

  return { can, on, ready, heard, asleep, listening, toggle: () => turn(!on) };
}

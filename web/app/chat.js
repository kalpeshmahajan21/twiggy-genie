"use client";

import { useEffect, useRef, useState } from "react";
import { call, streamChat } from "./api";
import Cart from "./cart";
import { canUseVoice, createBrowserVoice } from "./voice";
import VoiceBar from "./voice_bar";

const TOOL_NAMES = {
  search_restaurants: "Searching restaurants",
  get_menu: "Reading the menu",
  add_to_cart: "Updating the cart",
  view_cart: "Checking the cart",
  preview_order: "Preparing the bill",
  place_order: "Placing the order",
  track_order: "Tracking the order",
  cancel_order: "Cancelling the order",
};

// "max_price: 300, min_spice: 3". Ids mean nothing to the user, so they are left out.
function describe(args) {
  return Object.entries(args).filter(([key]) => !key.endsWith("_id")).map(([key, value]) => `${key}: ${value}`).join(", ");
}

export default function Chat({ onOpenProfile, onLogOut }) {
  // Each line is {role: "user" | "assistant" | "tool" | "error", text, ...}
  const [lines, setLines] = useState([]);
  const [cart, setCart] = useState(null);
  const [warning, setWarning] = useState(null);
  const [busy, setBusy] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState(null); // {state, text, problem}, or null without voice
  const [language, setLanguage] = useState("en-IN");
  const bottom = useRef(null);
  const voice = useRef(null); // made when the user first presses Speak
  const sendRef = useRef(null); // always the newest send, because the voice object keeps living

  useEffect(() => {
    if (canUseVoice()) setVoiceStatus({ state: "off" });
    return () => voice.current?.stop();
  }, []);

  useEffect(() => {
    Promise.all([call("/api/chat"), call("/api/cart")])
      .then(([chat, savedCart]) => { setLines(chat.messages); setCart(savedCart); })
      .catch(showProblem);
  }, []);

  useEffect(() => {
    bottom.current?.scrollIntoView();
  }, [lines]);

  function showProblem(problem) {
    if (problem.status === 401) onLogOut();
    else setLines((old) => [...old, { role: "error", text: problem.message }]);
  }

  function handle(event) {
    if (event.type === "text") {
      setLines((old) => {
        const last = old.at(-1);
        if (last?.role !== "assistant") return [...old, { role: "assistant", text: event.text }];
        return [...old.slice(0, -1), { ...last, text: last.text + event.text }];
      });
    }
    if (event.type === "tool_start") {
      const text = TOOL_NAMES[event.name] || event.name;
      setLines((old) => [...old, { role: "tool", text, details: describe(event.args), state: "running" }]);
    }
    if (event.type === "tool_end") {
      // A refused step becomes one friendly line. The technical reason is only in the server logs.
      const ending = event.ok ? { state: "done" } : { text: event.note, details: "", state: "" };
      setLines((old) => old.map((line) => (line.state === "running" ? { ...line, ...ending } : line)));
    }
    if (event.type === "cart") {
      setCart(event.cart);
      setWarning(null);
    }
    if (event.type === "preview") {
      setCart(event.preview);
      setWarning(event.preview.budget_warning);
    }
    if (event.type === "error") setLines((old) => [...old, { role: "error", text: event.message }]);
  }

  // Typed and spoken messages both come here. With voice on, the answer is also read aloud.
  async function send(text) {
    let answer = "";
    voice.current?.pause();
    setBusy(true);
    setLines((old) => [...old, { role: "user", text }]);
    try {
      await streamChat(text, (event) => {
        handle(event);
        if (event.type === "text") answer += event.text;
        if (event.type === "error") answer = event.message;
      });
    } catch (problem) {
      const shown = problem.status ? problem : new Error("The connection was lost. Please try again.");
      answer = shown.message;
      showProblem(shown);
    }
    setBusy(false);
    voice.current?.speak(answer);
  }

  useEffect(() => {
    sendRef.current = send;
  });

  function submit(event) {
    event.preventDefault();
    const box = event.target.elements.message;
    const text = box.value.trim();
    if (!text || busy) return;
    box.value = "";
    send(text);
  }

  function toggleVoice() {
    if (voiceStatus.state !== "off") return voice.current.stop();
    voice.current ||= createBrowserVoice({ onHeard: (text) => sendRef.current(text), onChange: setVoiceStatus });
    voice.current.start(language);
  }

  function changeLanguage(newLanguage) {
    setLanguage(newLanguage);
    voice.current?.setLanguage(newLanguage);
  }

  async function newChat() {
    try {
      await call("/api/chat", "DELETE");
      setLines([]);
    } catch (problem) {
      showProblem(problem);
    }
  }

  return (
    <div className="page">
      <header>
        <h1>CraveGenie</h1>
        <button onClick={newChat} disabled={busy}>New chat</button>
        <button onClick={onOpenProfile} disabled={busy}>Profile</button>
        <button onClick={onLogOut}>Log out</button>
      </header>
      <main>
        <div className="lines" aria-live="polite">
          {lines.length === 0 && <p>What are you craving? English, Hindi and Hinglish all work.</p>}
          {lines.map((line, index) => (
            <p key={index} className={line.role}>
              {line.text}
              {line.role === "tool" && (
                <small> {line.details && `(${line.details})`} {line.state}</small>
              )}
            </p>
          ))}
          {busy && <p className="tool">Thinking...</p>}
          <div ref={bottom} />
        </div>
        <VoiceBar status={voiceStatus} language={language} busy={busy} onToggle={toggleVoice} onLanguage={changeLanguage} />
        <form onSubmit={submit}>
          <input name="message" aria-label="Your message" maxLength={1000} autoComplete="off" autoFocus />
          <button disabled={busy}>Send</button>
        </form>
      </main>
      <Cart cart={cart} warning={warning} />
    </div>
  );
}

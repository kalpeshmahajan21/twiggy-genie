"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { call, followOrders, streamChat } from "./api";
import Cart from "./cart";
import DeliveryMap from "./delivery_map";
import LocationBox from "./location_box";
import { createOrderFollower } from "./order_updates";
import Suggestions from "./suggestions";
import VoiceBar from "./voice_bar";
import { canUseVoice, createBrowserVoice } from "./voice_browser";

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

const ORDER_TOOLS = ["place_order", "cancel_order"]; // after these there is news to follow

// "max_price: 300, min_spice: 3". Ids mean nothing to the user, so they are left out.
function describe(args) {
  return Object.entries(args).filter(([key]) => !key.endsWith("_id")).map(([key, value]) => `${key}: ${value}`).join(", ");
}

export default function Chat({ onOpenProfile, onLogOut }) {
  // Each line is {role: "user" | "assistant" | "tool" | "update" | "error", text, ...}
  const [lines, setLines] = useState([]);
  const [cart, setCart] = useState(null);
  const [warning, setWarning] = useState(null);
  const [maps, setMaps] = useState({}); // order id -> where its rider is. null for a cancelled order
  const [busy, setBusy] = useState(false);
  const [suggested, setSuggested] = useState(null);
  const [located, setLocated] = useState(null); // did the user share a location? null: we do not know yet
  const [voiceStatus, setVoiceStatus] = useState(null); // {state, text, problem}, or null without voice
  const bottom = useRef(null);
  const voice = useRef(null); // made when the user first presses Speak
  const follower = useRef(null); // pushes order updates into the chat
  const sendRef = useRef(null); // always the newest send, because the voice object keeps living

  useEffect(() => {
    if (canUseVoice()) setVoiceStatus({ state: "off" });
    return () => voice.current?.stop();
  }, []);

  useEffect(() => {
    Promise.all([call("/api/chat"), call("/api/cart"), call("/api/me")])
      .then(([chat, savedCart, profile]) => {
        setLines(chat.messages);
        setCart(savedCart);
        setLocated(profile.located);
        follower.current.start(); // an earlier order may still be on its way
      })
      .catch(showProblem);
    follower.current = createOrderFollower({
      open: followOrders,
      onUpdate: (text) => setLines((old) => [...old, { role: "update", text }]),
      onMap: (id, map) => setMaps((old) => ({ ...old, [id]: map })),
      wait: (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds)),
    });
    return () => follower.current.stop();
  }, []);

  // Distance and time in the cart and in the suggestions belong to the old place, so ask for them again.
  async function showNewPlace() {
    const [profile, savedCart, suggestions] = await Promise.all([call("/api/me"), call("/api/cart"), call("/api/suggestions")]);
    setLocated(profile.located);
    setCart(savedCart);
    setSuggested(suggestions);
  }

  const isEmpty = lines.every((line) => line.role === "update"); // nobody has said anything yet
  useEffect(() => {
    // The chat works without suggestions, so a problem here stays quiet.
    if (isEmpty) call("/api/suggestions").then(setSuggested).catch(() => {});
  }, [isEmpty]);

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
        // An order update may arrive in the middle of an answer. The answer still goes on in its own line.
        const at = old.findLastIndex((line) => line.role !== "update");
        if (old[at]?.role !== "assistant") return [...old, { role: "assistant", text: event.text }];
        return old.with(at, { ...old[at], text: old[at].text + event.text });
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
    let answer = ""; // for the voice
    let ordersChanged = false;
    voice.current?.pause(text);
    setBusy(true);
    setLines((old) => [...old, { role: "user", text }]);
    try {
      await streamChat(text, (event) => {
        handle(event);
        if (event.type === "text") answer += event.text;
        if (event.type === "error") answer = `${event.message}\n`;
        if (event.type === "tool_start" && answer) answer += "\n"; // what comes after a step is a new sentence
        if (event.type === "tool_end" && event.ok && ORDER_TOOLS.includes(event.name)) ordersChanged = true;
      });
    } catch (problem) {
      const shown = problem.status ? problem : new Error("The connection was lost. Please try again.");
      answer = shown.message;
      showProblem(shown);
    }
    setBusy(false);
    if (ordersChanged) follower.current.start();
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
    voice.current.start();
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
        <Link href="/why">Why Engine</Link>
        <button onClick={newChat} disabled={busy}>New chat</button>
        <button onClick={onOpenProfile} disabled={busy}>Profile</button>
        <button onClick={onLogOut}>Log out</button>
      </header>
      <main>
        <div className="lines" aria-live="polite">
          {isEmpty && <p>What are you craving? English, Hindi and Hinglish all work.</p>}
          {isEmpty && <Suggestions suggested={suggested} busy={busy} onChoose={send} />}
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
        <VoiceBar status={voiceStatus} busy={busy} onToggle={toggleVoice} />
        <form onSubmit={submit}>
          <input name="message" aria-label="Your message" maxLength={1000} autoComplete="off" autoFocus />
          <button disabled={busy}>Send</button>
        </form>
      </main>
      <div>
        <Cart cart={cart} warning={warning} />
        {located !== null && <LocationBox located={located} onChange={showNewPlace} />}
        {Object.entries(maps).map(([id, map]) => map && <DeliveryMap key={id} map={map} />)}
      </div>
    </div>
  );
}

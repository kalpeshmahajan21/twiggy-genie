"use client";

import { useEffect, useRef, useState } from "react";
import { lastTurn } from "./answers";
import { call, followOrders, streamChat } from "./api";
import Cart from "./cart";
import Conversation from "./conversation";
import DeliveryMap from "./delivery_map";
import Genie from "./genie";
import Home from "./home";
import { Back, Mic, Send } from "./icons";
import { createOrderFollower } from "./order_updates";
import { shareLocation } from "./share_location";
import TopBar from "./top_bar";
import { canUseVoice, createBrowserVoice } from "./voice_browser";
import { glow } from "./voice_level";
import VoiceMode from "./voice_mode";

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
  return Object.entries(args).filter(([key]) => !key.endsWith("_id") && key !== "replace_cart").map(([key, value]) => `${key}: ${value}`).join(", ");
}

// From this width the chat stands next to the home page. The same number is in style.css.
const isLaptop = () => window.matchMedia("(min-width: 1100px)").matches;

export default function Chat({ onOpenProfile, onLogOut }) {
  // Each line is {role: "user" | "assistant" | "tool" | "update" | "error" | "dishes" | "bill", text, ...}
  const [lines, setLines] = useState([]);
  const [cart, setCart] = useState(null);
  const [warning, setWarning] = useState(null);
  const [maps, setMaps] = useState({}); // order id -> where its rider is. null for a cancelled order
  const [busy, setBusy] = useState(false);
  const [suggested, setSuggested] = useState(null);
  const [profile, setProfile] = useState(null);
  const [home, setHome] = useState(null);
  const [homeProblem, setHomeProblem] = useState("");
  const [locating, setLocating] = useState(""); // what happens after "Use my location"
  const [chatOpen, setChatOpen] = useState(false); // on a phone or tablet: is the chat over the home page?
  const [draft, setDraft] = useState("");
  const [voiceOpen, setVoiceOpen] = useState(false);
  const [voiceFrom, setVoiceFrom] = useState({ x: 0, y: 0, line: 0 }); // where the circle starts, and how long the chat was
  const [voiceStatus, setVoiceStatus] = useState(null); // {state, text, problem}, or null without voice
  const panel = useRef(null); // the part of the chat that scrolls
  const box = useRef(null); // the text field
  const voiceArea = useRef(null);
  const focusNext = useRef(null);
  const voiceIsOpen = useRef(false); // for the browser's back button
  const level = useRef(0.2); // loudness for the voice screen
  const voice = useRef(null); // made when the user first presses Speak
  const follower = useRef(null); // pushes order updates into the chat
  const sendRef = useRef(null); // always the newest send, because the voice object keeps living

  useEffect(() => {
    if (canUseVoice()) setVoiceStatus({ state: "off" });
    return () => voice.current?.stop();
  }, []);

  useEffect(() => {
    Promise.all([call("/api/chat"), call("/api/cart"), call("/api/me")])
      .then(([chat, savedCart, me]) => {
        setLines(chat.messages);
        setCart(savedCart);
        setProfile(me);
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

  const loadHome = () => call("/api/home").then(setHome).catch((problem) => setHomeProblem(problem.message));
  useEffect(() => { loadHome(); }, []);

  // Distances in the cart and in the suggestions belong to the old place, so everything is asked again.
  async function locate() {
    setLocating("One moment...");
    try {
      const answer = await shareLocation();
      setLocating(answer.delivers ? "" : answer.message);
      if (!answer.delivers) return;
      const [me, savedCart, suggestions] = await Promise.all([call("/api/me"), call("/api/cart"), call("/api/suggestions"), loadHome()]);
      setProfile(me);
      setCart(savedCart);
      setSuggested(suggestions);
    } catch (problem) {
      setLocating(problem.message);
    }
  }

  const isEmpty = lines.every((line) => line.role === "update"); // nobody has said anything yet
  useEffect(() => {
    // The page works without suggestions, so a problem here stays quiet.
    if (isEmpty) call("/api/suggestions").then(setSuggested).catch(() => {});
  }, [isEmpty]);

  useEffect(() => {
    panel.current.scrollTop = panel.current.scrollHeight;
  }, [lines, busy, chatOpen]);

  // The browser's own back button also closes the chat or the voice screen.
  useEffect(() => {
    const close = () => {
      if (voiceIsOpen.current) leaveVoice();
      else setChatOpen(false);
    };
    window.addEventListener("popstate", close);
    return () => window.removeEventListener("popstate", close);
  }, []);

  function openChat() {
    if (chatOpen || isLaptop()) return;
    window.history.pushState(null, "");
    setChatOpen(true);
  }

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
      setLines((old) => [...old, { role: "tool", name: event.name, text, details: describe(event.args), state: "running" }]);
    }
    if (event.type === "tool_end") {
      // A refused step becomes one friendly line. The technical reason is only in the server logs.
      const ending = event.ok ? { state: "done" } : { text: event.note, details: "", state: "refused" };
      setLines((old) => old.map((line) => (line.state === "running" ? { ...line, ...ending } : line)));
    }
    if (event.type === "cart") {
      setCart(event.cart);
      setWarning(null);
    }
    if (event.type === "preview") {
      setCart(event.preview);
      setWarning(event.preview.budget_warning);
      setLines((old) => [...old, { role: "bill", bill: event.preview }]);
    }
    if (event.type === "dishes") setLines((old) => [...old, { role: "dishes", dishes: event.dishes }]);
    if (event.type === "error") setLines((old) => [...old, { role: "error", text: event.message }]);
  }

  // Typed and spoken messages both come here. With voice on, the answer is also read aloud.
  async function send(text) {
    let answer = ""; // for the voice
    let ordersChanged = false;
    if (!voiceOpen) openChat();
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
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    send(text);
  }

  // The screen opens as a circle from the pressed button.
  function openVoice(event) {
    const button = event.currentTarget.getBoundingClientRect();
    const area = voiceArea.current.getBoundingClientRect();
    setVoiceFrom({ x: button.x + button.width / 2 - area.x, y: button.y + button.height / 2 - area.y, line: lines.length });
    focusNext.current = event.currentTarget;
    setVoiceOpen(true);
    voiceIsOpen.current = true;
    window.history.pushState(null, "");
    startVoice();
  }

  function startVoice() {
    if (!canUseVoice()) return;
    voice.current ||= createBrowserVoice({
      onHeard: (text) => sendRef.current(text), onChange: setVoiceStatus, onLoudness: (loudness) => { level.current = glow(loudness); },
    });
    voice.current.start();
  }

  function leaveVoice() {
    voice.current?.stop();
    voiceIsOpen.current = false;
    setVoiceOpen(false);
  }

  const closeVoice = () => window.history.back(); // the same way as the browser's back button

  // When the voice screen is gone, the keyboard goes on where the user was, or in the text field.
  useEffect(() => {
    if (!voiceOpen) focusNext.current?.focus({ preventScroll: true });
  }, [voiceOpen]);

  // The chat takes over the step in the browser's history that the voice screen made.
  function typeInstead() {
    focusNext.current = box.current;
    if (chatOpen || isLaptop()) return closeVoice();
    leaveVoice();
    setChatOpen(true);
  }

  async function newChat() {
    try {
      await call("/api/chat", "DELETE");
      setLines([]);
    } catch (problem) {
      showProblem(problem);
    }
  }

  const turn = lastTurn(lines);
  const mood = busy ? "think" : turn.placed ? "done" : turn.refused ? "stop" : "hello";
  const hasAllergy = Boolean(profile?.allergens.length);
  return (
    <div className={`page ${chatOpen ? "chat-open" : ""}`}>
      <div className="behind" inert={(chatOpen || voiceOpen) && !isLaptop()}>
        <TopBar city={profile?.city} name={profile?.name} onProfile={onOpenProfile} onChat={openChat} />
        <Home home={home} suggested={suggested} name={profile?.name} problem={homeProblem} busy={busy} onAsk={send} onLocate={locate} locating={locating} />
      </div>
      <section className={`panel ${isEmpty ? "empty" : ""}`} aria-label="Genie">
        <div className="chat" inert={voiceOpen}>
          <div className="chat-head">
            <button className="round plain back" onClick={() => window.history.back()} aria-label="Back to the home page"><Back /></button>
            <b>Genie</b>
            <button className="grey" onClick={newChat} disabled={busy || isEmpty}>New chat</button>
          </div>
          <div className="chat-scroll" ref={panel}>
            <Conversation lines={lines} suggested={suggested} busy={busy} hasAllergy={hasAllergy} onSend={send} />
            <Cart cart={cart} warning={warning} />
            {Object.entries(maps).map(([id, map]) => map && <DeliveryMap key={id} map={map} />)}
          </div>
        </div>
        <div className="dock" inert={voiceOpen}>
          <button className="peek" onClick={openVoice} disabled={busy} aria-label="Talk to Genie"><Genie mood={mood} /></button>
          <form className="bar" onSubmit={submit}>
            <input ref={box} value={draft} onChange={(event) => setDraft(event.target.value)} aria-label="Message Genie"
              placeholder="Ask Genie for anything" maxLength={1000} autoComplete="off" enterKeyHint="send" />
            {draft.trim()
              ? <button className="round" disabled={busy} aria-label="Send"><Send /></button>
              : <button type="button" className="round" onClick={openVoice} disabled={busy} aria-label="Talk to Genie"><Mic /></button>}
          </form>
        </div>
        <div className="voice-area" ref={voiceArea}>
          <VoiceMode open={voiceOpen} from={voiceFrom} status={voiceStatus} level={level} turn={lastTurn(lines.slice(voiceFrom.line))} busy={busy}
            hasAllergy={hasAllergy} onSpeak={startVoice} onClose={closeVoice} onType={typeInstead} onSend={send} />
        </div>
      </section>
    </div>
  );
}

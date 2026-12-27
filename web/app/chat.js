"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { lastTurn } from "./answers";
import { call, followOrders, streamChat } from "./api";
import { billAfterAnswer, billAfterCart, isNews, waits, yesWord } from "./bill";
import Conversation from "./conversation";
import History from "./history";
import { addNamed, cardsOnPage, dishNow, namedCards } from "./glow";
import { wakeGreeting } from "./greeting";
import NameCard from "./name_card";
import { nameSound } from "./name_sound";
import Home from "./home";
import { Mic, Send, Stop } from "./icons";
import { createOrderFollower } from "./order_updates";
import OrderPage from "./order_page";
import { pathOf } from "./pages";
import Results, { Kinds } from "./results";
import { shareLocation } from "./share_location";
import TopBar from "./top_bar";
import TrackingPage from "./tracking_page";
import { callName } from "./steps";
import { useGlow } from "./use_glow";
import Invitation from "./invitation";
import { useWake } from "./use_wake";
import { withHerName } from "./wake";
import { canUseVoice, createBrowserVoice } from "./voice_browser";
import { forgetChat, rememberChat, startVisit } from "./visit";
import VoiceLight from "./voice_light";
import { herWords, myWords } from "./voice_words";
import Walker from "./walker";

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

const isLaptop = () => window.matchMedia("(min-width: 1100px)").matches; // the same number is in style.css

// The pages on the left and the chat on the right. page is the address, see pages.js. On a phone the chat is a page of its own.
export default function Chat({ page, invite, onInvited, onLogOut }) {
  // Each line is {role: "user" | "assistant" | "tool" | "update" | "error" | "dishes", text, ...}
  const [lines, setLines] = useState([]);
  const [list, setList] = useState(null); // what the newest search found
  const [bill, setBill] = useState(null); // the newest bill that waits for a yes, see bill.js
  const [cart, setCart] = useState(null);
  const [orders, setOrders] = useState([]); // orders of this visit, oldest first
  const [busy, setBusy] = useState(false);
  const [suggested, setSuggested] = useState(null);
  const [profile, setProfile] = useState(null);
  const [home, setHome] = useState(null);
  const [homeProblem, setHomeProblem] = useState("");
  const [locating, setLocating] = useState(""); // what happens after "Use my location"
  const [draft, setDraft] = useState("");
  const [talking, setTalking] = useState(false); // is voice mode on?
  const [slides, setSlides] = useState(false); // the chat moves only when the user opens or closes it
  const [fading, setFading] = useState(false); // voice mode was just closed: the light goes out
  const [status, setStatus] = useState(null); // {state, text, problem} from voice.js
  const [partial, setPartial] = useState(""); // the user's words while they still speak. Never sent anywhere
  const [said, setSaid] = useState(1); // how much of the newest answer Genie has said, from 0 to 1
  const [spoken, setSpoken] = useState({ text: "", named: [] }); // the answer that Genie reads aloud, and which letters are about which dish
  const [tried, setTried] = useState(false); // "Try it now" was pressed, and she was not called yet
  const log = useRef(null); // the part of the chat that scrolls
  const field = useRef(null); // the text field
  const slip = useRef(null); // the page with the bill
  const loudness = useRef(0); // of the user or of Genie, for the light and her mouth
  const voice = useRef(null); // made when the user first talks
  const follower = useRef(null); // pushes order updates into the chat
  const justOrdered = useRef(false);
  const talkFrom = useRef(0); // the first line of this talk
  const visit = useRef(null); // a promise of {id}: the chat that all messages of this visit go to
  const now = useRef({}); // the newest values, for functions that live longer than one drawing
  const shownPage = useRef("home"); // the page behind the chat on a phone
  if (page !== "chat") shownPage.current = page === "results" && !list ? "home" : page;

  useEffect(() => {
    now.current = { page, talking, backup: status?.backup, send, bill };
  });

  // Changes the page and its address. Back in the browser goes to the page before.
  function go(next) {
    if (next === now.current.page) return;
    if ([next, now.current.page].includes("chat") && !now.current.talking) {
      setSlides(true);
      setTimeout(() => setSlides(false), 600);
    }
    now.current.page = next;
    window.history.pushState(null, "", pathOf(next));
  }

  useEffect(() => {
    visit.current = startVisit(call);
    Promise.all([visit.current, call("/api/cart/screen"), call("/api/me")])
      .then(([chat, savedCart, me]) => {
        setLines(chat.messages);
        setCart(savedCart);
        setProfile(me);
        follower.current.start(); // an earlier order may still be on its way
      })
      .catch(showProblem);
    follower.current = createOrderFollower({
      open: followOrders,
      onUpdate: (text, status) => { if (isNews(status, now.current.bill)) setLines((old) => [...old, { role: "update", text }]); },
      onOrder: (order) => {
        setOrders((old) => (old.some((one) => one.id === order.id) ? old.map((one) => (one.id === order.id ? order : one)) : [...old, order]));
        if (justOrdered.current && order.status === "PLACED") {
          setBill(null);
          go("tracking");
        }
        if (order.status === "PLACED") justOrdered.current = false;
      },
      wait: (milliseconds) => new Promise((resolve) => setTimeout(resolve, milliseconds)),
    });
    return () => {
      follower.current.stop();
      voice.current?.stop();
    };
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
      const [me, savedCart, suggestions] = await Promise.all([call("/api/me"), call("/api/cart/screen"), call("/api/suggestions"), loadHome()]);
      setProfile(me);
      setCart(savedCart);
      setBill(null);
      setSuggested(suggestions);
      if (left === "results" && list?.query) send(list.query); // the same search again, now from here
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
    log.current.scrollTop = 0; // the newest words. The list is upside down in style.css, so it also stays there when the panel changes
  }, [lines, busy, page, talking, said, partial]);

  // On a phone the light of the voice is over the lower part. The total of a long bill must stay above it.
  useEffect(() => {
    if (page === "order" && bill && talking && !isLaptop()) slip.current.querySelector(".total").scrollIntoView({ block: "end" });
  }, [page, bill, talking]);

  useLayoutEffect(() => { // before the next drawing, so the chat is never seen for a moment
    if (!talking) return;
    return () => {
      setFading(true);
      setTimeout(() => setFading(false), 350);
    };
  }, [talking]);

  // ---------- Messages ----------

  function showProblem(problem) {
    if (problem.status === 401) onLogOut();
    else setLines((old) => [...old, { role: "error", text: problem.message }]);
  }

  // The page on the left follows what Genie does.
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
      setLines((old) => [...old, { role: "tool", name: event.name, text: TOOL_NAMES[event.name] || event.name, state: "running" }]);
    }
    if (event.type === "tool_end") {
      // A refused step becomes one friendly line. The technical reason is only in the server logs.
      const ending = event.ok ? { state: "done" } : { text: event.note, state: "refused" };
      setLines((old) => old.map((line) => (line.state === "running" ? { ...line, ...ending } : line)));
      if (event.ok && ["place_order", "cancel_order"].includes(event.name)) {
        justOrdered.current = event.name === "place_order";
        follower.current.start(); // there is news to follow
      }
    }
    if (event.type === "cart") {
      setCart(event.cart);
      const ordered = justOrdered.current; // it can change before the next drawing
      setBill((old) => billAfterCart(old, event.cart, ordered));
    }
    if (event.type === "preview") {
      setBill(event.preview);
      go("order");
    }
    if (event.type === "dishes") {
      setLines((old) => [...old, { role: "dishes", dishes: event.dishes, title: event.title }]);
      if (event.title) {
        setList({ ...event, id: Date.now() });
        if (now.current.page !== "chat" || now.current.talking || isLaptop()) go("results");
      }
    }
    if (event.type === "bill_refused") setBill(null); // the user said no. The page shows the cart
    if (event.type === "error") setLines((old) => [...old, { role: "error", text: event.message }]);
  }

  // Typed, pressed and spoken messages all come here. In voice mode the answer is also read aloud.
  // interruptedAt: how much of the last answer was said (0 to 1) when the user talked over Genie.
  async function send(text, dishId, understood, orderId, interruptedAt) {
    let answer = ""; // for the voice
    let named = [];
    let isLast = false; // nothing is open after this answer, so the voice may close by itself
    setSpoken({ text: "", named });
    setSaid(now.current.talking ? 0 : 1);
    voice.current?.pause(text);
    setBusy(true);
    setPartial("");
    setLines((old) => [...old, { role: "user", text, understood }]);
    try {
      visit.current = visit.current.catch(() => startVisit(call)); // the first try may have failed without internet
      const chat = await visit.current;
      await streamChat(text, { dish_id: dishId, order_id: orderId, chat_id: chat.id, interrupted_at: interruptedAt, voice: now.current.talking && !now.current.backup }, (event) => {
        handle(event);
        if (event.type === "text") {
          named = addNamed(named, answer, event.named);
          const ids = namedCards(named);
          setList((old) => cardsOnPage(old, ids));
          answer += event.text;
        }
        if (event.type === "rest") isLast = true;
        if (event.type === "model") voice.current?.modelStarts();
        if (event.type === "done") voice.current?.times.server(event.timing);
        if (event.type === "error") answer = `${event.message}\n`;
        if (event.type === "tool_start" && answer) answer += "\n"; // what comes after a step is a new sentence
      });
    } catch (problem) {
      const shown = problem.status ? problem : new Error("The connection was lost. Please try again.");
      answer = shown.message;
      showProblem(shown);
    }
    setBusy(false);
    setBill(billAfterAnswer);
    setSpoken({ text: answer, named, places: now.current.places });
    if (now.current.talking) voice.current.speak(answer, now.current.places, isLast);
    else setSaid(1);
  }

  function submit(event) {
    event.preventDefault();
    const text = draft.trim();
    if (!text || busy) return;
    setDraft("");
    send(text);
  }

  // ---------- Voice ----------

  function prepareVoice() {
    voice.current ||= createBrowserVoice({
      onHeard: (text, understood, interruptedAt) => now.current.send(text, undefined, understood, undefined, interruptedAt),
      onPartial: (words) => setPartial(withHerName(words)),
      onSaid: setSaid,
      onLoudness: (loud) => { loudness.current = loud; },
      onChange: (next) => {
        setStatus(next);
        if (!["listening", "thinking"].includes(next.state)) setPartial("");
        if (next.state !== "off") return;
        setTalking(false);
        if (next.problem) setLines((old) => [...old, { role: "update", text: next.problem }]);
      },
    });
  }

  // first: {say} or {heard}, see start() in voice.js
  function startTalking(first) {
    if (!canUseVoice()) return showProblem(new Error("Voice does not work in this browser. Please type your message."));
    if (page === "chat" && !isLaptop()) go(shownPage.current); // the chat becomes a sheet over that page
    window.history.pushState(null, ""); // so Back closes the voice and does not leave the page
    talkFrom.current = lines.length;
    setTalking(true);
    now.current.talking = true; // send() may run before the next drawing
    document.activeElement?.blur(); // else the space bar presses the microphone button again and does not stop Genie
    prepareVoice();
    voice.current.start(first);
  }

  const myName = callName(profile);
  const wake = useWake({
    quiet: talking || busy,
    onProblem: (text) => showProblem(new Error(text)),
    async onWake(text) {
      setTried(false);
      prepareVoice();
      if (await voice.current.mayPlay()) startTalking(text ? { heard: text } : { say: nameSound.toSay(myName, suggested?.meal), show: wakeGreeting(myName, suggested?.meal) });
      else if (text) send(text); // without sound she answers in the chat
      else setLines((old) => [...old, { role: "update", text: "I heard you. Click the page once, so your browser lets me speak." }]);
    },
  });

  // The invitation to "Hey Genie". A browser that cannot do it gets the normal voice.
  const invites = invite && page === "home" && !talking && !waits(bill);
  useEffect(() => { if (invite && !invites) onInvited(); }, [invite, invites]); // something else is more important, so it does not come later
  function tryVoice() {
    onInvited();
    if (!wake.can) return startTalking();
    setTried(true);
    if (!wake.on) wake.toggle(); // the browser asks for the microphone now
  }
  // Everything for a greeting at once: the saved sounds, and "Hi Kalpesh!" as a sound of its own. That one waits for the suggestions, because they know the meal of the day.
  useEffect(() => {
    if (wake.on && wake.can) prepareVoice(); // loads the saved sounds
    if (wake.on && wake.can && myName && suggested) nameSound.prepare(wakeGreeting(myName, suggested?.meal));
  }, [wake.on, wake.can, myName, suggested]);
  const hint = wake.asleep ? "Tap Genie to wake me." : tried && wake.listening && (wake.ready ? "Say: “Hey Genie”" : "One moment, the microphone opens.");

  function stopTalking() {
    voice.current?.stop();
    setSaid(1);
  }

  useEffect(() => {
    if (!talking) return;
    const onKey = (event) => {
      if (event.key === "Escape") stopTalking();
      if (event.key !== " " || event.target.closest("input, button, a")) return;
      event.preventDefault(); // the page would scroll
      voice.current.interrupt();
    };
    const onBack = () => {
      stopTalking();
      window.history.replaceState(null, "", pathOf(now.current.page)); // Back closed the voice, so the page stays
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("popstate", onBack);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("popstate", onBack);
    };
  }, [talking]);

  // The old chat stays in the history.
  function newChat() {
    forgetChat();
    visit.current = startVisit(call);
    visit.current.catch(showProblem);
    setLines([]);
    setList(null);
    setBill(null); // it belongs to the old chat, so a yes here cannot order it
    if (page === "results") go("home");
  }

  function continueChat(chat) {
    rememberChat(chat.id);
    visit.current = Promise.resolve(chat);
    setLines(chat.messages);
    setList(null);
    setBill(null);
    go(isLaptop() ? "home" : "chat");
  }

  async function afterDelete(id) {
    if ((await visit.current).id === id) newChat();
  }

  // ---------- The screen ----------

  const turn = lastTurn(lines);
  const mood = busy ? "think" : turn.placed ? "done" : turn.refused ? "stop" : "hello";
  const hasAllergy = Boolean(profile?.allergens.length);
  const left = shownPage.current;
  const news = [];
  if (waits(bill) || cart?.items.length) news.push("order");
  const talk = lines.slice(talkFrom.current);
  const glow = talking && status?.state === "speaking" ? dishNow(spoken.named, spoken.text, said, spoken.places) : null;
  useGlow(slip, glow);
  if (orders.some((order) => !["DELIVERED", "CANCELLED"].includes(order.status))) news.push("tracking");
  const micButton = (
    <button type="button" className="round" onClick={() => (talking ? stopTalking() : startTalking())} disabled={busy && !talking} aria-label={talking ? "Stop talking" : "Talk to Genie"}>
      {talking ? <Stop /> : <Mic />}
    </button>
  );
  return (
    <div className={`app ${page === "chat" ? "in-chat" : ""} ${talking ? "talking" : ""} ${slides ? "slides" : ""} ${fading ? "fading" : ""}`}>
      <TopBar page={isLaptop() ? left : page === "history" ? "chat" : page} news={news} city={profile?.city} name={callName(profile)} onGo={go} />
      <main className={`stage on-${left}`}>
        <div className="view" key={left === "results" ? list.id : left} ref={slip}>
          {left === "home" && <Home home={home} suggested={suggested} name={callName(profile)} hint={hint} problem={homeProblem} nameCard={<NameCard profile={profile} onSaved={setProfile} />} busy={busy} onAsk={send} onLocate={locate} locating={locating} />}
          {left === "results" && list.kinds && <Kinds list={list} glow={glow} busy={busy} hasAllergy={hasAllergy} onAsk={(name) => send(name)} onBack={() => go("home")} />}
          {left === "results" && !list.kinds && <Results key={list.id} list={list} glow={glow} busy={busy} onLocate={locate} locating={locating} hasAllergy={hasAllergy} onAsk={send} onBack={() => go("home")} />}
          {left === "order" && <OrderPage yes={yesWord(lines.findLast((line) => line.role === "assistant")?.text ?? "")} bill={bill} cart={cart} order={orders.at(-1)} city={profile?.city} busy={busy} onSend={send} onTrack={() => go("tracking")} />}
          {left === "tracking" && <TrackingPage orders={orders} />}
          {left === "history" && <History busy={busy} onAgain={(order) => send("Order again", undefined, undefined, order.id)} onContinue={continueChat} onDeleted={afterDelete} />}
        </div>
        {!talking && !["tracking", "history"].includes(left) && <Walker mood={mood} heard={wake.heard} disabled={busy} onTalk={() => startTalking()} />}
        {!talking && ( // on a phone: the way into the chat
          <div className="quick small-only">
            <div className="bar"><button className="grey" onClick={() => { go("chat"); setTimeout(() => field.current.focus(), 100); }}>Ask Genie for anything</button>{micButton}</div>
          </div>
        )}
      </main>
      <section className="panel" aria-label="Genie">
        <div className="chat-head">
          <b>Genie</b>
          <span><button className="grey small-only" onClick={() => go("history")}>History</button><button className="grey" onClick={newChat} disabled={busy || isEmpty}>New chat</button></span>
        </div>
        <div className="log" ref={log}>
          <Conversation lines={lines} name={callName(profile)} suggested={suggested} busy={busy} partial={partial} said={said} onSend={send} onSeeAll={() => go("results")} />
        </div>
        <VoiceLight on={talking} status={status} loudness={loudness} mine={myWords(talk, partial)} hers={herWords(talk)} onTap={() => voice.current.interrupt()} />
        {wake.can && !talking && (
          <label className="wake">
            <input type="checkbox" role="switch" checked={wake.on} onChange={wake.toggle} />
            <span><b>Listen for “Hey Genie”</b><span className="grey">Your browser listens for the words. Chrome sends this sound to Google.</span></span>
          </label>
        )}
        <form className="bar" onSubmit={submit}>
          <input ref={field} value={draft} onChange={(event) => setDraft(event.target.value)} aria-label="Message Genie"
            placeholder="Ask Genie for anything" maxLength={1000} autoComplete="off" enterKeyHint="send" />
          {draft.trim() ? <button className="round" disabled={busy} aria-label="Send"><Send /></button> : micButton}
        </form>
      </section>
      {invites && <Invitation can={wake.can} onTry={tryVoice} onClose={onInvited} />}
    </div>
  );
}

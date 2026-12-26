"use client";

import { useCallback, useEffect, useState } from "react";
import { call, forgetToken, saveToken } from "./api";
import { Allergies, Diets, Field, ONLY_EIGHT, PasswordField, Tiles } from "./form_fields";
import Genie, { Logo } from "./genie";
import { Back } from "./icons";
import { CityIcon, FoodPattern } from "./line_drawings";
import { CITIES } from "./profile";
import { callName, firstNameFrom, pageForError, passwordHint, PIN, readStep, slicesFor, STATES, STEPS, toSignup } from "./steps";
import { isFirstVisit, markVisited } from "./visit";

const isStill = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const MOODS = ["point", "away", "point", "wait", "point", "done"]; // Genie in each step. She does not look at the password

// ---------- The film ----------

// The film is a file of its own, so nobody waits for it. If it does not load or breaks, the entrance is there.
function Film({ onEnd }) {
  const [Player, setPlayer] = useState(null);
  useEffect(() => {
    markVisited();
    import("./film_page").then((file) => setPlayer(() => file.default)).catch(onEnd);
    const tooLong = setTimeout(onEnd, 20000); // also if the browser never draws
    const onKey = (event) => { if (event.key === "Escape") onEnd(); };
    window.addEventListener("keydown", onKey);
    return () => {
      clearTimeout(tooLong);
      window.removeEventListener("keydown", onKey);
    };
  }, [onEnd]);
  return (
    <main className="film">
      {Player && <Player onEnd={onEnd} />}
      <button className="skip" onClick={onEnd} autoFocus>Skip</button>
    </main>
  );
}

// ---------- The six questions ----------

function Question({ step, answers, problem }) {
  const [typed, setTyped] = useState(answers); // only for the lines that change while the user types
  const read = (event) => setTyped((old) => ({ ...old, [event.target.name]: event.target.value }));
  if (step === "email") {
    return (
      <>
        <h1>What is your email?</h1>
        <Field label="Email" icon="mail"><input name="email" type="email" required autoFocus maxLength={254} autoComplete="email" placeholder="you@example.com" defaultValue={answers.email} /></Field>
        {!problem && <p className="hint">Only for your login. We do not send you anything.</p>}
      </>
    );
  }
  if (step === "password") {
    const password = typed.password ?? "";
    return (
      <>
        <h1>Choose a password.</h1>
        <PasswordField minLength={8} maxLength={128} autoFocus autoComplete="new-password" defaultValue={answers.password} onChange={read} />
        <p className={`hint ${password.length >= 8 ? "good" : ""}`} aria-live="polite">{passwordHint(password)}</p>
      </>
    );
  }
  if (step === "city") {
    return (
      <>
        <h1>Where are you?</h1>
        <Tiles label="City" name="city" options={Object.fromEntries(CITIES.map((city) => [city, city]))} chosen={[answers.city]} Icon={CityIcon} />
      </>
    );
  }
  if (step === "address") {
    return (
      <>
        <h1>Where should the food go?</h1>
        <AddressFields answers={answers} pinRequired autoFocus />
      </>
    );
  }
  if (step === "diet") {
    return (
      <>
        <h1>What do you eat?</h1>
        <Diets chosen={answers.diet} />
        <h2>Any allergies? Tap all that apply.</h2>
        <Allergies chosen={answers.allergens} />
        <p className="hint">{ONLY_EIGHT}</p>
      </>
    );
  }
  const name = callName({ name: typed.name?.trim(), nickname: typed.nickname?.trim() });
  return (
    <>
      <h1>What should Genie call you?</h1>
      <Field label="Your name" icon="person"><input name="name" required autoFocus maxLength={40} autoComplete="given-name" defaultValue={answers.name} onChange={read} /></Field>
      <Field label="Nickname (optional)" icon="heart"><input name="nickname" maxLength={30} autoComplete="nickname" defaultValue={answers.nickname} onChange={read} /></Field>
      <p className="hint">{name && `Genie will say: “Welcome, ${name}.”`}</p>
    </>
  );
}

function AddressFields({ answers, pinRequired, autoFocus }) {
  return (
    <>
      <Field label="Flat, house, building" icon="house"><input name="address" required autoFocus={autoFocus} maxLength={140} autoComplete="address-line1" placeholder="Flat 12, Modern Colony" defaultValue={answers.address} /></Field>
      <Field label="Street, area, landmark" icon="map"><input name="address_line2" maxLength={140} autoComplete="address-line2" placeholder="Shivajinagar, near the station" defaultValue={answers.address_line2} /></Field>
      <div className="two pin-row">
        <Field label="PIN code" icon="num"><input name="pincode" required={pinRequired} inputMode="numeric" pattern={PIN} title="6 digits, the first is not 0" maxLength={6} autoComplete="postal-code" placeholder="411005" defaultValue={answers.pincode} /></Field>
        <Field label="City and state" icon="pin" fixed><input value={`${answers.city}, ${STATES[answers.city]}`} readOnly tabIndex={-1} /></Field>
      </div>
    </>
  );
}

// ---------- The entrance ----------

// view: "start", "login", or the number of the question.
export default function Entrance({ onLogIn }) {
  const [film, setFilm] = useState(() => isFirstVisit() && !isStill());
  const [view, setView] = useState("start");
  const [answers, setAnswers] = useState({}); // also the password. Only here, in the memory of the page
  const [problem, setProblem] = useState("");
  const [sending, setSending] = useState(false);
  const endFilm = useCallback(() => setFilm(false), []);
  const isQuestion = typeof view === "number";

  function show(next) {
    setProblem("");
    setView(next);
  }

  // getToken asks our server. Then Genie says welcome, with the name if there is one.
  async function enter(getToken) {
    setProblem("");
    setSending(true);
    try {
      saveToken((await getToken()).token);
      onLogIn(callName(await call("/api/me").catch(() => null))); // without a name she only says welcome
    } catch (error) {
      forgetToken();
      setSending(false);
      setProblem(error.message);
      if (isQuestion) setView(pageForError(error));
    }
  }

  function logIn(event) {
    event.preventDefault();
    const data = new FormData(event.target);
    enter(() => call("/api/auth/login", "POST", { email: data.get("email"), password: data.get("password") }));
  }

  function answer(event) {
    event.preventDefault();
    const all = { ...answers, ...readStep(STEPS[view], new FormData(event.target)) };
    if (view === 0 && all.name === undefined) all.name = firstNameFrom(all.email);
    setAnswers(all);
    if (view < STEPS.length - 1) show(view + 1);
    else enter(() => call("/api/auth/signup", "POST", toSignup(all)));
  }

  function goBack() {
    const form = document.querySelector(".pane form");
    if (isQuestion) setAnswers((old) => ({ ...old, ...readStep(STEPS[view], new FormData(form)) })); // also what is not finished
    show(isQuestion && view > 0 ? view - 1 : "start");
  }

  if (film) return <Film onEnd={endFilm} />;
  const demo = (path) => enter(() => call(path, "POST"));
  const alert = problem && <p role="alert" className="hint error">{problem}</p>;
  return (
    <main className={`entrance ${isQuestion ? "asks" : ""}`}>
      <section className="side">
        <FoodPattern width={900} height={1000} />
        <div className="say"><p className="logo"><Logo size={58} />CraveGenie</p><p>Say what you crave. Genie finds it, you say yes.</p></div>
        <div className="on-white"><Genie mood={isQuestion ? MOODS[view] : "hello"} filled={isQuestion ? slicesFor(view) : 8} /></div>
      </section>
      <section className="pane">
        <FoodPattern width={1100} height={1000} seed={11} />
        {view !== "start" && <div className="stepbar"><button onClick={goBack} disabled={sending}><Back />Back</button>{isQuestion && <span className="grey">{view + 1} of {STEPS.length}</span>}</div>}
        {view === "start" && (
          <div className="box">
            <h1>Hungry? Just say it.</h1>
            <button className="wide lemon" disabled={sending} onClick={() => demo("/api/auth/demo")}>Try the demo</button>
            <small>No account needed. You get your own private demo in Bengaluru.</small>
            <button className="wide" disabled={sending} onClick={() => demo("/api/auth/demo?regular=true")}>Try as a regular customer</button>
            <small>The same, with 30 days of sample orders, so you see what Genie learns.</small>
            {alert}
            <p className="or">or use your own account</p>
            <div className="two"><button className="wide" onClick={() => show("login")}>Log in</button><button className="wide black" onClick={() => show(0)}>Create account</button></div>
            <button className="intro" onClick={() => setFilm(true)}>Watch the intro</button>
          </div>
        )}
        {view === "login" && (
          <form className="box" onSubmit={logIn}>
            <h1>Welcome back.</h1>
            <Field label="Email" icon="mail"><input name="email" type="email" required autoFocus autoComplete="email" placeholder="you@example.com" /></Field>
            <PasswordField autoComplete="current-password" />
            {alert}
            <button className="wide lemon" disabled={sending}>Log in</button>
            <p className="new-here">New here? <button type="button" onClick={() => show(0)}>Create an account</button></p>
          </form>
        )}
        {isQuestion && (
          <form key={view} className={`box ${[2, 3, 4].includes(view) ? "broad" : ""}`} onSubmit={answer}>
            <Question step={STEPS[view]} answers={answers} problem={problem} />
            {alert}
            <button className="wide lemon" disabled={sending}>{view < STEPS.length - 1 ? "Continue" : "Finish"}</button>
          </form>
        )}
      </section>
    </main>
  );
}

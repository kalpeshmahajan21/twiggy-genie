"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { call } from "./api";
import { AddressFields, Allergies, Diets, Field, ONLY_EIGHT, Switch } from "./form_fields";
import Genie, { Logo } from "./genie";
import { Back } from "./icons";
import Learned from "./learned_list";
import { CityIcon, ChoiceIcon, FieldIcon, FoodPattern } from "./line_drawings";
import { mayLeave, useCloseGuard } from "./leave_guard";
import LocationBox from "./location_box";
import { changedFields, CITIES, readProfile } from "./profile";
import { callName, STATES } from "./steps";
import WakeCard from "./wake_card";
import { balanceLine } from "./wallet";

const FIRST_LIMIT = 2000; // rupees of demo money, offered when the wallet is switched on

function Card({ title, icon, children }) {
  return <section className="sheet"><h2><i>{icon}</i>{title}</h2>{children}</section>;
}

// The city decides the state. The user cannot change the state alone.
function CityFields({ saved }) {
  const [city, setCity] = useState(saved);
  return (
    <>
      <Field label="City" icon={<CityIcon name={city} size={26} />}>
        <select name="city" defaultValue={saved} onChange={(event) => setCity(event.target.value)}>{CITIES.map((one) => <option key={one}>{one}</option>)}</select>
      </Field>
      <Field label="State" icon="pin" fixed><input value={STATES[city]} readOnly tabIndex={-1} /></Field>
    </>
  );
}

function WalletFields({ profile, busy, onFill }) {
  const [on, setOn] = useState(Boolean(profile.wallet_limit));
  return (
    <>
      <Switch on={on} onChange={setOn}>Demo wallet</Switch>
      {on
        ? <Field label="Wallet limit in rupees" icon="wallet"><input name="wallet_limit" type="number" min="1" max="100000" required defaultValue={profile.wallet_limit ?? FIRST_LIMIT} /></Field>
        : <input type="hidden" name="wallet_limit" value="" />}
      <p>{balanceLine(profile)}</p>
      {profile.wallet_limit && <button type="button" className="link" disabled={busy} onClick={onFill}>Add demo money</button>}
    </>
  );
}

export default function ProfilePage({ onChanged, onClose, onLogOut }) {
  const [profile, setProfile] = useState(null); // what our server has
  const [changes, setChanges] = useState({}); // what is different in the form
  const [version, setVersion] = useState(0); // a new number makes the fields show what our server kept
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const form = useRef(null);
  const isChanged = Object.keys(changes).length > 0;
  useCloseGuard(isChanged);
  useEffect(() => onChanged(isChanged), [isChanged]); // page.js asks before it closes this page

  useEffect(() => {
    call("/api/me").then(setProfile).catch(showProblem);
  }, []);

  // After every change in the form, and after our server sent a new profile. The wallet switch changes a field only after React has drawn it.
  const compare = () => setTimeout(() => form.current && setChanges(changedFields(profile, readProfile(new FormData(form.current)))));
  useEffect(() => { if (profile) compare(); }, [profile, version]);

  function showProblem(problem) {
    if (problem.status === 401) onLogOut();
    else setError(problem.message);
  }

  async function change(send, done) {
    setMessage("");
    setError("");
    setBusy(true);
    try {
      setProfile(await send());
      setMessage(done);
      setBusy(false);
      return true;
    } catch (problem) {
      showProblem(problem);
      setBusy(false);
      return false;
    }
  }

  async function submit(event) {
    event.preventDefault();
    const isSaved = await change(() => call("/api/me", "PATCH", changes), "Saved. Your next order will use this.");
    if (isSaved) setVersion(version + 1);
  }

  const showPlace = () => call("/api/me").then(setProfile).catch(showProblem); // after "Use my location" or its delete button
  const fillWallet = () => change(() => call("/api/wallet/fill", "POST"), "Demo money added.");
  const forgetFood = () => change(() => call("/api/me", "PATCH", { comfort_food: null }), "Comfort food deleted.");
  const askFirst = (event) => { if (!mayLeave(isChanged)) event.preventDefault(); };

  const name = callName(profile);
  return (
    <main className="profile">
      <FoodPattern width={1500} height={236} seed={8} />
      <header>
        <span className="brand"><Logo size={28} />CraveGenie</span>
        <button onClick={onClose}><Back />Back to home</button>
      </header>
      <div className="who">
        <span className="initial" aria-hidden="true">{name ? [...name][0].toUpperCase() : <FieldIcon name="person" />}</span>
        <div><h1>{name || "Your profile"}</h1><span>{profile && (profile.email ?? "Demo account")}</span></div>
        <div className="on-white"><Genie mood="hello" /></div>
      </div>
      {error && !profile && <p role="alert" className="sheet">{error}</p>}
      {profile && (
        <form key={version} ref={form} onSubmit={submit} onChange={compare}>
          <div className="sheets">
            <div>
              <Card title="About you" icon={<FieldIcon name="person" />}>
                <div className="two">
                  <Field label="Name" icon="person"><input name="name" maxLength={40} autoComplete="given-name" placeholder="Optional" defaultValue={profile.name ?? ""} /></Field>
                  <Field label="Nickname" icon="heart"><input name="nickname" maxLength={30} autoComplete="nickname" placeholder="Optional" defaultValue={profile.nickname ?? ""} /></Field>
                </div>
              </Card>
              <Card title="Delivery address" icon={<FieldIcon name="house" />}>
                {/* a new location can change the city and the address, and the key makes the fields show it */}
                <AddressFields key={`${profile.city} ${profile.address}`} saved={profile}><CityFields saved={profile.city} /></AddressFields>
                <LocationBox located={profile.located} onChange={showPlace} />
              </Card>
            </div>
            <div>
              <Card title="Diet" icon={<ChoiceIcon name="veg" />}><Diets chosen={profile.diet} /></Card>
              <Card title="Allergies" icon={<ChoiceIcon name="tree_nut" />}><Allergies chosen={profile.allergens} /><p>{ONLY_EIGHT}</p></Card>
              <Card title="Comfort food" icon={<FieldIcon name="food" />}>
                <Field label="Genie offers this first on a bad day" icon="heart"><input key={profile.comfort_food} name="comfort_food" maxLength={100} placeholder="Dal khichdi" defaultValue={profile.comfort_food ?? ""} /></Field>
                <p>We keep only the food, never your mood.</p>
                {profile.comfort_food && <button type="button" className="link" disabled={busy} onClick={forgetFood}>Delete comfort food</button>}
              </Card>
            </div>
            <div>
              <Card title="Money" icon={<FieldIcon name="wallet" />}>
                <Field label="Usual budget for one order" icon="rs"><input name="budget" type="number" min="1" placeholder="Optional" defaultValue={profile.budget ?? ""} /></Field>
                <WalletFields profile={profile} busy={busy} onFill={fillWallet} />
              </Card>
              <Card title="Hey Genie" icon={<FieldIcon name="mic" />}><WakeCard /></Card>
              <Card title="What Genie learned" icon={<FieldIcon name="book" />}><Learned onProblem={showProblem} /></Card>
              <section className="sheet links">
                <Link href="/why" onClick={askFirst}>Why dishes were left out</Link>
                <Link href="/soon" onClick={askFirst}>Coming soon</Link>
                <button type="button" onClick={() => mayLeave(isChanged) && onLogOut()}>Log out<FieldIcon name="out" /></button>
              </section>
            </div>
          </div>
          {isChanged && <div className="unsaved"><span role={error ? "alert" : "status"}>{error || "You have changes that are not saved."}</span><button className="wide lemon" disabled={busy}>Save</button></div>}
        </form>
      )}
      {profile && !isChanged && (error || message) && <p key={error || message} role={error ? "alert" : "status"} className="unsaved done">{error || message}</p>}
    </main>
  );
}

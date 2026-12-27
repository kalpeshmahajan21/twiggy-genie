import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";
import config from "../next.config.mjs";
import { cardsOnPage, dishNow, namedCards } from "../app/glow.js";
import { invitationText, inviteAt, markInvited, mayInvite } from "../app/invitation_film.js";
import { photoOf, retryAfter } from "../app/photos.js";
import { evenOut } from "../app/sound_level.js";
import { HINDI_NAMES, spokenForm } from "../app/spelling.js";
import { speakable } from "../app/voice.js";
import { afterWakeWords, createWake, withHerName } from "../app/wake.js";

const css = readFileSync(new URL("../app/style.css", import.meta.url), "utf8");
const rule = (selector) => css.split("\n").find((line) => line.startsWith(`${selector} {`)) ?? "";

test("the chat slides only when the user opens or closes it, not when the voice is closed", () => {
  assert.doesNotMatch(rule(".panel"), /transition/);
  assert.match(rule(".slides .panel"), /transition: transform/);
  assert.match(rule(".fading .panel .log, .fading .panel .bar, .fading .panel .chat-head, .fading .panel .wake"), /display: none/);
});

test("the cards of all dishes that she names in one answer go first, each once", () => {
  assert.deepEqual(namedCards([{ dish_id: "b" }, { dish_id: "a" }, { dish_id: "b" }]), ["b", "a"]);
});

test("if she names a size that has no card in the short list, the page shows all its dishes", () => {
  const list = { title: "Desserts", kinds: [{ dish_id: "a" }], dishes: [{ dish_id: "a" }, { dish_id: "b" }], named: [] };
  assert.equal(cardsOnPage(list, ["a"]).kinds, list.kinds);
  assert.deepEqual(cardsOnPage(list, ["b"]), { ...list, kinds: undefined, named: ["b"] });
  assert.deepEqual(cardsOnPage(list, ["x"]), list); // it is in no list, so nothing changes
  assert.equal(cardsOnPage(null, ["a"]), null);
});

// ---------- Part B ----------

test("hey genie wakes her however Chrome writes it", () => {
  for (const text of ["Hey Jenny", "Heyjini", "heygenie", "hijenny", "aye genie", "Hey Jinni order a dosa", "um hey genie", "Ok. Hey Jenny"]) assert.notEqual(afterWakeWords(text), null, text);
  assert.equal(afterWakeWords("heyjini two dosa"), "two dosa");
  assert.equal(withHerName("Heyjini two dosa"), "Hey Genie two dosa");
});

test("a person with the name Jenny does not wake her in the middle of a sentence", () => {
  for (const text of ["I told her hey Jenny come here", "and then we said hi Jenny", "Jenny", "they genie", "I saw a genie", "monkey jenny"]) assert.equal(afterWakeWords(text), null, text);
});

function listener() {
  const made = [], woken = [], heard = [];
  class Recognition { constructor() { made.push(this); } start() { this.running = true; } abort() { this.running = false; } }
  const wake = createWake({ Recognition, onWake: (text) => woken.push(text), onHeard: () => heard.push(1), onProblem: () => {}, wait: () => new Promise(() => {}) });
  wake.start();
  const hears = (isFinal, ...texts) => made.at(-1).onresult({ resultIndex: 0, results: [Object.assign(texts.map((transcript) => ({ transcript })), { isFinal })] });
  return { made, woken, heard, hears };
}

test("the second or the fifth idea of the browser counts too", () => {
  const t = listener();
  assert.equal(t.made[0].maxAlternatives, 5);
  t.hears(true, "hey general two dosa", "a journey two dosa", "Hey Genie two dosa");
  assert.deepEqual(t.woken, ["two dosa"]);
});

test("she shows at once that she heard her name, once, before the sentence is over", () => {
  const t = listener();
  t.hears(false, "hey genie");
  t.hears(false, "hey genie two");
  assert.deepEqual([t.heard.length, t.woken.length], [1, 0]);
});

test("the voice has its own spelling, in the letters of the sentence, and the screen keeps the names", () => {
  assert.equal(spokenForm("सबसे अच्छी rating: Schezwan Fried Rice (Combo), ₹228 से।"), "सबसे अच्छी rating: शेज़वान फ्राइड राइस कॉम्बो, 228 रुपये से।");
  assert.match(spokenForm("Best rated is Schezwan Fried Rice (Combo), ₹228."), /^Best rated is \w+ Fried Rice Combo, 228 rupees\.$/);
  assert.match(spokenForm("Masala Dosa (Coastal) (Large) है"), /^मसाला डोसा कोस्टल large है$/);
  assert.equal(speakable("Schezwan Fried Rice (Combo)"), "Schezwan Fried Rice (Combo)");
});

test("every dish of our data has a Hindi spelling, and its photo", () => {
  assert.equal(Object.keys(HINDI_NAMES).length, 46);
  for (const name of Object.keys(HINDI_NAMES)) {
    assert.doesNotMatch(HINDI_NAMES[name], /[a-z]/i);
    for (const size of ["", "small/"]) assert.ok(existsSync(new URL(`../public/food/${size}${name.toLowerCase().replaceAll(" ", "-")}.webp`, import.meta.url)), size + name);
  }
});

test("a restaurant is said without its number, if no other one has the same name", () => {
  assert.equal(spokenForm("₹228 from Grill Cafe 59."), "228 rupees from Grill Cafe.");
  assert.equal(spokenForm("From Grill Cafe 59 or Grill Cafe 7."), "From Grill Cafe 59 or Grill Cafe 7.");
  assert.equal(spokenForm("From Grill Cafe 59.", ["Grill Cafe 7", "Grill Cafe 59"]), "From Grill Cafe 59.");
  assert.equal(spokenForm("From Grill Cafe 59.", ["Grill Co 7", "Grill Cafe 59"]), "From Grill Cafe.");
});

test("the right card glows with the new spelling", () => {
  const text = "मुझे 2 मिले। Schezwan Fried Rice (Combo), ₹228 से, और Gulab Jamun (Large), ₹90 से।";
  const at = (words) => text.indexOf(words);
  const named = [{ dish_id: "rice", from: at("Schezwan"), to: at("Gulab") }, { dish_id: "sweet", from: at("Gulab"), to: text.length }];
  const said = spokenForm(text);
  const share = (words) => (said.indexOf(words) + 1) / said.length;
  assert.deepEqual([share("मुझे"), share("शेज़वान"), share("228"), share("गुलाब"), share("90")].map((when) => dishNow(named, text, when)), [null, "rice", "rice", "sweet", "sweet"]);
});

const RATE = 24000;
const tone = (loud, seconds = 1) => Float32Array.from({ length: RATE * seconds }, (_, i) => loud * Math.sin(i / 7));
const strength = (samples) => Math.sqrt(samples.slice(1000, -1000).reduce((sum, one) => sum + one * one, 0) / (samples.length - 2000));

test("a quiet and a loud part of an answer are equally loud, and nothing is cut", () => {
  const [quiet, loud] = [tone(0.08), tone(0.7)].map((sound) => { evenOut(sound, RATE); return sound; });
  assert.ok(Math.abs(strength(quiet) / strength(loud) - 1) < 0.02);
  const click = tone(0.05);
  click[9000] = 0.9; // one sharp letter
  evenOut(click, RATE);
  assert.ok(Math.max(...click) <= 0.96);
});

test("pauses do not make a part louder, silence stays silent, and both ends are soft", () => {
  const [short, long] = [tone(0.2), new Float32Array(RATE * 3)];
  long.set(tone(0.2), RATE);
  evenOut(short, RATE);
  evenOut(long, RATE);
  assert.ok(Math.abs(Math.max(...short) / Math.max(...long) - 1) < 0.05);
  assert.equal(Math.abs(short[0]) + Math.abs(short.at(-1)), 0);
  assert.ok(Math.abs(short[60]) < 0.6 * Math.max(...short));
  const nothing = new Float32Array(100);
  evenOut(nothing, RATE);
  assert.ok(nothing.every((one) => one === 0));
});

test("a photo that fails is tried again after 1 and 3 seconds, and its address has a version", () => {
  assert.deepEqual([retryAfter(0), retryAfter(1), retryAfter(2)], [1000, 3000, null]);
  assert.match(photoOf("Rasmalai (Large)"), /^\/food\/rasmalai\.webp\?v=\d+$/);
  assert.match(photoOf("Rasmalai", { small: true }), /^\/food\/small\/rasmalai\.webp\?v=\d+$/);
  assert.notEqual(photoOf("Rasmalai", { tries: 1 }), photoOf("Rasmalai"));
});

test("a photo may be kept for a year", async () => {
  const [rule] = await config.headers();
  assert.equal(rule.source, "/food/:path*");
  assert.deepEqual(rule.headers, [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }]);
});

test("the parts that only scroll never have the black frame, and everything else keeps it", () => {
  assert.match(rule(":focus-visible"), /outline: 3px solid/);
  assert.match(rule(".view:focus-visible, .log:focus-visible, .chips:focus-visible"), /outline: none/);
});

// ---------- Part C ----------

const store = (saved = {}) => ({ getItem: (key) => saved[key] ?? null, setItem: (key, value) => { saved[key] = value; } });

test("the invitation comes once, only on the home page, and never to somebody who has Hey Genie on", () => {
  const browser = store();
  assert.equal(mayInvite("/", browser), true);
  assert.equal(mayInvite("/order", browser), false);
  markInvited(true, browser);
  assert.equal(mayInvite("/", browser), false);
  assert.equal(mayInvite("/", store({ cravegenie_wake: "on" })), false);
  assert.equal(mayInvite("/", { getItem() { throw new Error("blocked"); } }), false);
});

test("in the picture she sleeps, a woman says Hey Genie, and she wakes up", () => {
  const [asleep, called, awake] = [0.5, 1.8, 3.8].map(inviteAt);
  assert.ok(asleep.includes(">z<") && !asleep.includes("Hey Genie") && !asleep.includes("Hungry"));
  assert.ok(called.includes("Hey Genie") && !called.includes("Hungry"));
  assert.ok(awake.includes("Hi! Hungry?") && !awake.includes(">z<"));
  assert.equal(inviteAt(7.8), called); // it repeats
});

test("a browser that cannot wake her gets no promise, and the sentence about Google is there for the others", () => {
  assert.match(invitationText(true).small, /Chrome sends this sound to Google/);
  assert.match(invitationText(true).title, /Say “Hey Genie”/);
  assert.match(invitationText(false).small, /cannot wake her by name/);
  assert.doesNotMatch(invitationText(false).title + invitationText(false).small, /Hey Genie|Google/);
});

test("on a laptop the film has 15% white on each side, on a phone it fills the page", () => {
  assert.match(rule(".film-frame"), /inset: 0;/);
  assert.match(css, /@media \(min-width: 761px\) \{\s*\.film-frame \{ inset: 15%; \}/);
});

test("on a phone she rests inside the text box, and the words begin after her", () => {
  assert.match(rule(".walker"), /left: 20px; bottom: 1\dpx; width: 40px;/);
  assert.match(rule(".walker + .quick .bar"), /padding-left: 5\dpx;/);
});

test("the row of restaurants has its own class, so it does not get the black border of the big buttons", () => {
  const home = readFileSync(new URL("../app/home.js", import.meta.url), "utf8");
  assert.match(rule(".wide"), /box-shadow: inset/);
  assert.match(home, /className=\{`row \$\{places \? "places" : ""\}/);
  assert.doesNotMatch(css, /\.row\.wide/);
});

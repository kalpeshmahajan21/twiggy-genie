// The greeting after "Hey Genie", and the question for a name.
import assert from "node:assert/strict";
import { test } from "node:test";
import { asksForName, markNameAsked } from "../app/ask_name.js";
import { greetingShown } from "../app/voice_words.js";
import { settle, setup } from "./fake_voice.js";

test("the microphone is open before she greets, because opening it can swallow the first word", async () => {
  let open;
  const t = setup({ micReady: new Promise((resolve) => { open = resolve; }) });
  t.voice.start({ say: "Hi!", show: "Hi Asha!" });
  await settle();
  assert.deepEqual(t.log, ["open mic"]);
  open();
  await settle();
  assert.deepEqual(t.log, ["open mic", "say Hi!"]);
});

test("a microphone that fails does not stop the greeting", async () => {
  const t = setup({ micReady: Promise.reject(new Error("busy")) });
  t.voice.start({ say: "Hi!" });
  await settle();
  assert.equal(t.log.at(-1), "say Hi!");
});

test("only the greeting is on the voice screen, and only while she says it", async () => {
  const t = setup();
  t.voice.start({ say: "Hi!", show: "Hi Asha!" });
  await settle();
  assert.equal(greetingShown(t.last()), "Hi Asha!");
  t.soundStarts();
  assert.equal(greetingShown(t.last()), "Hi Asha!");
  await t.spoken();
  assert.equal(greetingShown(t.last()), "");
  await t.record("sound");
  await t.hears("a dosa");
  t.voice.speak("I found 8. Which one?");
  t.soundStarts();
  assert.equal(greetingShown(t.last()), "");
});

test("an account without a name is asked once, a demo user never", () => {
  const saved = {};
  const store = { getItem: (key) => saved[key] ?? null, setItem: (key, value) => { saved[key] = value; } };
  const account = { email: "a@b.test", name: null, nickname: null };
  assert.equal(asksForName(account, store), true);
  assert.equal(asksForName(null, store), false);
  assert.equal(asksForName({ ...account, email: null }, store), false); // a demo user
  assert.equal(asksForName({ ...account, name: "Asha" }, store), false);
  assert.equal(asksForName({ ...account, nickname: "Ash" }, store), false);
  markNameAsked(store);
  assert.equal(asksForName(account, store), false);
});

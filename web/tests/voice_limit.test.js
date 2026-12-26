import assert from "node:assert/strict";
import { test } from "node:test";
import { hearSound, speakText } from "../app/api.js";
import { createSpeaker } from "../app/voice.js";

// The server refuses voice, as it does when today's rupees for all users are used up. No real call is made.
globalThis.localStorage = { getItem: () => null };
globalThis.fetch = async () => Response.json({ error: { code: "voice_limit", message: "Our voice has reached its limit for today." } }, { status: 429 });

test("when the voice limit is reached, the browser says the whole answer", async () => {
  const log = [];
  const speaker = createSpeaker({
    prepare: speakText,
    play: async () => log.push("sarvam"),
    playBackup: async (text) => { log.push(text); }, // once, so it is one voice
    silence: () => {},
    rest: async () => {},
  });
  await speaker.say("Here is your bill. Place this order?", { onSound: () => log.push("our voice starts") });
  assert.deepEqual(log, ["Here is your bill. Place this order?"]); // all by the browser, and nothing by our voice
});

test("when the voice limit is reached, hearing fails too, so the browser listens", async () => {
  await assert.rejects(hearSound(new ArrayBuffer(8)), { status: 429 });
});

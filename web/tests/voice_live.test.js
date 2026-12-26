// The live connection against a pretend socket.
import assert from "node:assert/strict";
import test from "node:test";
import { createEndOfSpeech } from "../app/voice.js";
import { createLive, hearWith } from "../app/voice_live.js";

function setup(options) {
  const socket = { sent: [], closed: false, send(message) { this.sent.push(message); }, close() { this.closed = true; } };
  const partials = [];
  const live = createLive({ open: () => socket, token: "t", interrupted: false, onPartial: (text) => partials.push(text), wait: () => new Promise(() => {}), ...options });
  return { socket, live, partials, says: (answer) => socket.onmessage({ data: JSON.stringify(answer) }) };
}

test("the login goes first and in a message, and no sound is lost while the connection opens", async () => {
  const t = setup();
  t.live.push("a");
  t.live.push("b");
  assert.deepEqual(t.socket.sent, []);
  t.socket.onopen();
  t.live.push("c");
  const heard = t.live.finish();
  assert.deepEqual(t.socket.sent, [JSON.stringify({ token: "t", interrupted: false }), "a", "b", "c", JSON.stringify({ end: true })]);
  t.says({ type: "partial", text: "do masala" });
  assert.deepEqual(t.partials, ["do masala"]);
  t.says({ type: "heard", text: "दो मसाला डोसा", clear: true, understood: "2 Masala Dosa" });
  assert.equal((await heard).understood, "2 Masala Dosa");
  assert.equal(t.socket.closed, true);
});

test("a problem, a closed connection or a slow answer use today's way, with the recording", async () => {
  const today = async (wav, interrupted) => ({ text: `${wav} ${interrupted}`, clear: true });
  const failing = [(t) => t.says({ type: "error", message: "busy" }), (t) => t.socket.onclose(), (t) => t.socket.onerror()];
  for (const fail of failing) {
    const t = setup();
    fail(t); // also if it fails long before the person has finished
    assert.equal((await hearWith(today)({ live: t.live, wav: async () => "sound" }, true)).text, "sound true");
  }
  const slow = setup({ wait: async () => {} });
  assert.equal((await hearWith(today)({ live: slow.live, wav: async () => "sound" }, false)).text, "sound false");
  assert.equal((await hearWith(today)({ live: null, wav: async () => "sound" }, false)).text, "sound false");
});

test("the 25 second limit of the server is an answer too", async () => {
  const t = setup();
  t.socket.onopen();
  t.says({ type: "heard", text: "ek dosa", clear: true, understood: "" });
  t.live.push("late"); // is not sent any more
  assert.equal(t.socket.sent.length, 1);
  assert.equal((await t.live.finish()).text, "ek dosa");
});

test("nothing is sent to our server before somebody speaks, and a short pause does not cut a sentence", () => {
  let begun = 0;
  const isOver = createEndOfSpeech(1, false, () => { begun += 1; });
  let time = 0;
  const hear = (loudness, milliseconds) => { let answer = null; for (const end = time + milliseconds; time < end && !answer; time += 50) answer = isOver(loudness, time); return answer; };
  assert.equal(hear(0.004, 2000), null);
  assert.equal(begun, 0);
  hear(0.1, 600);
  assert.equal(begun, 1);
  assert.equal(hear(0.004, 1150), null); // "2 masala dosa ... aur ek vada pav"
  hear(0.1, 600);
  assert.equal(hear(0.004, 1300), "speech");
  assert.equal(begun, 1);
});

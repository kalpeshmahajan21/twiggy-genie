// The small file /pcm.js gives the live words. A slow network must not keep the user waiting for "Listening".
import assert from "node:assert/strict";
import { test } from "node:test";
import { createPieces } from "../app/microphone.js";

function browser(addModule) {
  const seen = { isClosed: false };
  globalThis.AudioContext = class {
    audioWorklet = { addModule };
    close() { seen.isClosed = true; }
    createMediaStreamSource() { return { connect() {} }; }
  };
  globalThis.AudioWorkletNode = class { port = {}; };
  return seen;
}

test("if the file for the live words is slow, the recording starts without it", { timeout: 3000 }, async () => {
  const seen = browser(() => new Promise(() => {}));
  assert.equal(await createPieces({}, () => {}), null);
  assert.equal(seen.isClosed, true);
});

test("normally there are live words, and without the file there are none", async () => {
  const seen = browser(async () => {});
  assert.ok(await createPieces({}, () => {}));
  assert.equal(seen.isClosed, false);
  browser(async () => { throw new Error("not found"); });
  assert.equal(await createPieces({}, () => {}), null);
});

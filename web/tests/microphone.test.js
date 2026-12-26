import assert from "node:assert/strict";
import { test } from "node:test";
import { createMicrophone, createSilenceCheck } from "../app/microphone.js";

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));

function setup({ allowed = false } = {}) {
  const log = [];
  const streams = [];
  const answers = [];
  const microphone = createMicrophone({
    isAllowed: async () => allowed,
    getStream: () => new Promise((resolve, reject) => {
      const stream = { live: true, getTracks: () => [{ stop: () => { stream.live = false; } }] };
      log.push("ask");
      answers.push({ allow() { streams.push(stream); resolve(stream); }, block: () => reject(new Error("NotAllowedError")) });
    }),
  });
  return { microphone, log, streams, async allow() { answers.shift().allow(); await settle(); }, async block() { answers.shift().block(); await settle(); } };
}

test("right after the first permission the microphone is closed and opened again by code, once", async () => {
  const t = setup();
  const questions = [];
  const opened = t.microphone.open(() => questions.push("question"));
  await settle();
  assert.deepEqual(questions, ["question"]);
  await t.allow();
  assert.equal(t.streams[0].live, false);
  await t.allow();
  assert.equal(await opened, t.streams[1]);
  assert.equal(t.streams[1].live, true);
  t.microphone.close();
  const again = t.microphone.open(() => questions.push("question"));
  await settle();
  await t.allow();
  assert.equal(await again, t.streams[2]);
  assert.equal(t.log.length, 3);
  assert.equal(questions.length, 1);
});

test("with a permission from before it opens once and asks nothing", async () => {
  const t = setup({ allowed: true });
  const opened = t.microphone.open(() => assert.fail("no question"));
  await settle();
  await t.allow();
  assert.equal(await opened, t.streams[0]);
  assert.equal(await t.microphone.open(), t.streams[0]);
  assert.equal(t.log.length, 1);
});

test("two recordings that start while the question is open share one microphone", async () => {
  const t = setup({ allowed: true });
  const both = [t.microphone.open(), t.microphone.open()];
  await settle();
  await t.allow();
  const [one, two] = await Promise.all(both);
  assert.equal(one, two);
  assert.equal(t.log.length, 1);
});

test("closed while the question is open: the answer that comes later turns no microphone on", async () => {
  const t = setup({ allowed: true });
  t.microphone.open();
  await settle();
  t.microphone.close();
  await t.allow();
  assert.equal(t.streams[0].live, false);
});

test("after a no the next press asks again", async () => {
  const t = setup();
  const opened = t.microphone.open(() => {});
  opened.catch(() => {});
  await settle();
  await t.block();
  await assert.rejects(opened);
  t.microphone.open(() => {});
  await settle();
  assert.equal(t.log.length, 2);
});

test("only zeros for almost 5 seconds means that the microphone is dead, and this is said once", () => {
  const isDead = createSilenceCheck();
  assert.equal(isDead(0, 1000), false);
  assert.equal(isDead(0, 4500), true);
  assert.equal(isDead(0, 9000), false);
});

test("a very quiet room is not dead", () => {
  const isDead = createSilenceCheck();
  isDead(0, 100);
  isDead(0.00001, 200);
  assert.equal(isDead(0, 4600), false);
  assert.equal(isDead(0, 20000), false);
});

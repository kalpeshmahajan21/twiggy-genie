// A new visit starts a new chat, and a refresh keeps it.
import assert from "node:assert/strict";
import test from "node:test";
import { forgetChat, startVisit, whenText } from "../app/visit.js";

function browser(answers) {
  const saved = {};
  const asked = [];
  const store = { getItem: (key) => saved[key] ?? null, setItem: (key, value) => { saved[key] = String(value); }, removeItem: (key) => { delete saved[key]; } };
  const call = async (path, method = "GET") => {
    asked.push(`${method} ${path}`);
    const answer = answers.shift();
    if (answer instanceof Error) throw answer;
    return answer;
  };
  return { store, call, asked };
}

test("a new visit gets a new, empty chat, and a refresh keeps it", async () => {
  const { store, call, asked } = browser([{ id: 7 }, { messages: [{ role: "user", text: "hi" }] }, { id: 8 }]);
  assert.deepEqual(await startVisit(call, store), { id: 7, messages: [] });
  assert.deepEqual(await startVisit(call, store), { id: 7, messages: [{ role: "user", text: "hi" }] });
  forgetChat(store); // the tab was closed, or the user logged out
  assert.equal((await startVisit(call, store)).id, 8);
  assert.deepEqual(asked, ["POST /api/chats", "GET /api/chat?chat_id=7", "POST /api/chats"]);
});

test("a deleted chat is replaced, but another problem does not lose the chat", async () => {
  const gone = Object.assign(new Error("no"), { status: 404 });
  const { store, call } = browser([{ id: 7 }, new Error("no internet"), gone, { id: 9 }]);
  await startVisit(call, store);
  await assert.rejects(startVisit(call, store), /no internet/);
  assert.equal((await startVisit(call, store)).id, 9);
});

test("the time of an old chat is short", () => {
  const now = new Date(2026, 11, 26, 18, 0);
  assert.match(whenText(new Date(2026, 11, 26, 17, 16).toISOString(), now), /^Today, 5:16/);
  assert.match(whenText(new Date(2026, 11, 25, 23, 50).toISOString(), now), /^Yesterday, 11:50/);
  assert.match(whenText(new Date(2026, 11, 3, 13, 20).toISOString(), now), /^3 Dec, 1:20/);
});

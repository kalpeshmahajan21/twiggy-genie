// The opening film is one function of time
import assert from "node:assert/strict";
import { test } from "node:test";
import { END, filmAt } from "../app/film.js";
import { isFirstVisit, markVisited } from "../app/visit.js";

const seconds = Array.from({ length: END * 20 + 1 }, (_, i) => i / 20);

test("every picture is complete, on a laptop and on a phone", () => {
  for (const [width, height] of [[1536, 730], [390, 760]]) {
    for (const t of seconds) {
      const { drawing, viewBox, captionShown } = filmAt(t, width, height);
      assert.doesNotMatch(drawing + viewBox, /NaN|undefined|Infinity|null/, `second ${t}`);
      assert.ok(captionShown >= 0 && captionShown <= 1.001);
      const opened = [...drawing.matchAll(/<(g|text|clipPath)\b/g)].length;
      assert.equal([...drawing.matchAll(/<\/(g|text|clipPath)>/g)].length, opened, `second ${t}`);
    }
  }
});

test("the same second is always the same picture", () => {
  assert.deepEqual(filmAt(6.2, 1536, 730), filmAt(6.2, 1536, 730));
});

test("the story: welcome, they speak, Genie finds it, they say yes, it arrives", () => {
  const has = (t, words) => filmAt(t, 1536, 730).drawing.includes(words);
  assert.deepEqual([1.5, 6, 10, 14].map((t) => filmAt(t, 1536, 730).caption), ["Welcome to CraveGenie", "Say what you crave", "Genie finds it. You say yes.", "And it is on its way"]);
  assert.deepEqual([2, 6.5, 8.5, 9.5].map((t) => has(t, "One masala dosa")), [false, true, true, false]);
  assert.deepEqual([6.5, 8.5].map((t) => has(t, "दो veg biryani")), [false, true]);
  assert.deepEqual([6, 10, 12.5].map((t) => has(t, "₹184")), [false, true, false]);
  assert.deepEqual([10, 11].map((t) => has(t, ">Yes<") && has(t, ">हाँ<")), [false, true]);
});

test("on a phone the camera shows the person who speaks", () => {
  const middle = (t) => Number(filmAt(t, 390, 760).viewBox.split(" ")[0]) + 330;
  assert.deepEqual([1, 6.5, 8.5, 10.5].map((t) => Math.round(middle(t))), [800, 335, 1300, 800]);
});

test("the film is only for the first visit in this browser, and a browser without storage has no film", () => {
  const kept = {};
  const store = { getItem: (key) => kept[key] ?? null, setItem: (key, value) => { kept[key] = value; } };
  assert.equal(isFirstVisit(store), true);
  markVisited(store);
  assert.equal(isFirstVisit(store), false);
  const broken = { getItem() { throw new Error("blocked"); }, setItem() { throw new Error("blocked"); } };
  assert.equal(isFirstVisit(broken), false);
  assert.doesNotThrow(() => markVisited(broken));
});

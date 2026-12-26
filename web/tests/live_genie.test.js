// Genie on the yellow side: where her eyes look.
import assert from "node:assert/strict";
import { test } from "node:test";
import { eyesTo, typedAt } from "../app/live_genie_eyes.js";

const GENIE = { left: 100, top: 300, width: 200, height: 400 }; // her eyes are around x 200, y 440

test("her eyes go towards the point, but only a little", () => {
  const right = eyesTo({ x: 900, y: 440 }, GENIE);
  assert.ok(right.x === 9 && Math.abs(right.y) < 0.01);
  const up = eyesTo({ x: 200, y: 0 }, GENIE);
  assert.ok(Math.abs(up.x) < 0.01 && up.y === -6);
  assert.ok(eyesTo({ x: 210, y: 440 }, GENIE).x < 1); // very near: she looks straight ahead
  assert.deepEqual(eyesTo({ x: 200, y: 440 }, GENIE), { x: 0, y: 0 });
});

test("while the user types she looks at the last letter, and never past the field", () => {
  const field = { left: 1000, top: 200, width: 300, height: 56 };
  assert.deepEqual(typedAt(field, 0), { x: 1044, y: 228 });
  assert.ok(typedAt(field, 10).x > typedAt(field, 5).x);
  assert.equal(typedAt(field, 500).x, 1000 + 44 + 230);
});

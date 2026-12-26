// Where Genie's eyes look on the entrance. Two small sums without a browser, so they can be tested.
const FAR = 220; // pixels. From here on her eyes are at the side
const SIDE = 9;
const UP = 6;

// point: what she looks at. box: her drawing on the screen. Returns how far her eyes move inside the drawing.
export function eyesTo(point, box) {
  const x = point.x - (box.left + box.width / 2);
  const y = point.y - (box.top + box.height * 0.35);
  const distance = Math.hypot(x, y) || 1;
  const much = Math.min(1, distance / FAR);
  return { x: (x / distance) * SIDE * much, y: (y / distance) * UP * much };
}

// The place of the last letter in a field, about 8.5 pixels for each letter
export const typedAt = (field, letters) => ({ x: field.left + 44 + Math.min(letters * 8.5, field.width - 70), y: field.top + field.height / 2 });

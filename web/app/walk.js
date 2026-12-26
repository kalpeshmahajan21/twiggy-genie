// Genie's walk along the bottom of the page: slow steps, a stop, a look to both sides, and back at the end.
const SPEED = 46; // pixels per second

// Returns walk(time in seconds, widest x) => {x, step, look}. step is -1 to 1 for the feet, look moves her face.
export function createWalk(random = Math.random) {
  let x = 24;
  let direction = 1;
  let walking = false;
  let until = 2.5;
  let last = 0;
  return (time, widest) => {
    const passed = Math.min(0.05, Math.max(0, time - last)); // after a break she does not jump
    last = time;
    if (time > until) {
      walking = !walking;
      until = time + (walking ? 4 + random() * 4 : 2.6);
    }
    if (walking) x += direction * passed * SPEED;
    if (x >= widest) direction = -1;
    if (x <= 0) direction = 1;
    x = Math.max(0, Math.min(widest, x));
    return { x, step: walking ? Math.sin(time * 7.5) : 0, look: walking ? direction * 13 : Math.sin(time * 1.9) * 15 };
  };
}

// Genie's walk along the bottom of the page: slow steps, a stop, a look to both sides, and back at the end.
const SPEED = 46; // pixels per second
const HURRY = 3; // times faster, if the page scrolled a price under her
const LOOK_AHEAD = 0.1; // seconds
const LOOK_AGAIN = 0.25; // seconds. The page can scroll under her

const HIGHEST = 240; // pixels

// How high she stands above the bottom of the page: 0, or just above a row of names. isFree(x, lift): are there no words behind her?
export function liftOver(isFree, widest) {
  const places = Array.from({ length: 25 }, (_, i) => (i * widest) / 24);
  for (let lift = 0; lift <= HIGHEST; lift += 8) {
    if (places.filter((x) => isFree(x, lift)).length > places.length / 3) return lift;
  }
  return 0;
}

// Returns walk(time in seconds, widest x, isFree, mayWalk, isClear) => {x, step, look}. step is -1 to 1 for the feet, look moves her face.
// isFree(x): is there no price and no button where she would stand? She never stops on one. mayWalk is false while she thinks.
// isClear(x): is there no price? While she walks, a price is like a wall: she turns back.
export function createWalk(random = Math.random) {
  let x = 24;
  let direction = 1;
  let walking = false;
  let until = 2.5;
  let last = 0;
  let nextLook = 0;
  let free = true;
  let clear = true;
  let nextAhead = 0;
  let hurryUntil = 0;
  return (time, widest, isFree = () => true, mayWalk = true, isClear = () => true) => {
    const passed = Math.min(0.05, Math.max(0, time - last)); // after a break she does not jump
    last = time;
    const wantsToStand = walking ? time > until || !mayWalk : time <= until || !mayWalk;
    if (wantsToStand && time >= nextLook) {
      free = isFree(x);
      nextLook = time + LOOK_AGAIN;
    }
    const walksNow = !wantsToStand || !free;
    if (walksNow !== walking) {
      walking = walksNow;
      until = time + (walking ? 4 + random() * 4 : 2.6);
      if (walking && wantsToStand) until = time; // she only looks for a free place
    }
    if (walking && time >= nextAhead) {
      const wasClear = clear;
      clear = isClear(x);
      nextAhead = time + LOOK_AHEAD;
      if (wasClear && !clear) {
        direction = -direction;
        hurryUntil = time + 2;
      }
    }
    if (walking) x += direction * passed * SPEED * (!clear && time < hurryUntil ? HURRY : 1);
    if (x >= widest) direction = -1;
    if (x <= 0) direction = 1;
    x = Math.max(0, Math.min(widest, x));
    return { x, step: walking ? Math.sin(time * 7.5) : 0, look: walking ? direction * 13 : Math.sin(time * 1.9) * 15 };
  };
}

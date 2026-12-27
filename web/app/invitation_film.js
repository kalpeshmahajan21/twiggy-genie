// The invitation to "Hey Genie": when it comes, its words, and its little film.
import { at, bubble, ease, genie, INK, LEMON, soundWave, woman } from "./film_drawings.js";

const INVITED = "cravegenie_invited";
const FLOOR = 270;
const LOOP = 6; // seconds
const FULL = Array(8).fill(1);
const TIRED = [1, 1, 0.35, 0.35, 0.35, 0.35, 0.35, 0.35]; // the lemon on her belly while she sleeps

// Once a day, and only if the user came to the home page and "Hey Genie" is off. If the browser keeps nothing, it never comes, or it would come every time.
const dayOf = (date) => `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`;
const NEVER = "never";

export function mayInvite(path, store, now = new Date()) {
  try {
    const saved = store ?? localStorage;
    const last = saved.getItem(INVITED);
    return path === "/" && last !== NEVER && last !== dayOf(now) && saved.getItem("cravegenie_wake") !== "on";
  } catch {
    return false;
  }
}
function write(value, store) {
  try {
    (store ?? localStorage).setItem(INVITED, value);
  } catch {} // then mayInvite is false too
}
// can: see invitationText. A browser that cannot do it gets the window only once.
export const markInvited = (can, store, now = new Date()) => write(can ? dayOf(now) : NEVER, store);
export const neverInvite = (store) => write(NEVER, store);

// can: this browser can listen for her name.
export const invitationText = (can) => (can ? {
  title: "Say “Hey Genie” and order without touching anything.",
  text: "Genie wakes up only when she hears her name. Turn it off any time.",
  small: "Your browser asks for the microphone. Chrome sends this sound to Google to find the two words.",
} : {
  title: "Tap the yellow button and just talk.",
  text: "Then say “Hey Genie, one masala dosa”. She finds it, you say yes.",
  small: "Your browser asks for the microphone. This browser cannot wake her by name.",
});

// The drawing at a time in seconds, 560 wide and 300 high: she sleeps, a woman says "Hey Genie", she wakes up.
export function inviteAt(time) {
  const t = Math.round((time % LOOP) * 1000) / 1000;
  const calls = t > 1 && t < 2.5;
  const awake = ease(2.3, 2.8, t) * (1 - ease(5.6, 6, t));
  const talks = t > 3 && t < 4.7;
  const isUp = awake > 0.5;
  const talk = Math.abs(Math.sin(t * 12));
  const zzz = [0, 1, 2].map((i) => {
    const way = (t * 0.45 + i / 3) % 1;
    return `<text x="${478 + way * 26}" y="${118 - way * 42}" font-size="${13 + way * 11}" fill="${INK}" opacity="${Math.sin(way * Math.PI)}">z</text>`;
  }).join("");
  return [
    `<path d="M0,${FLOOR}H560" stroke="${INK}" stroke-width="3.5"/>`,
    at(96, FLOOR, 0.5, woman(1, 1, calls ? 0.3 + 0.7 * talk : 0, isUp)),
    at(430, FLOOR, 0.62 + 0.05 * awake, genie(isUp
      ? { arms: talks ? "wave" : "up", eyes: talks ? "open" : "joy", mouth: talks ? "talk" : "open", talk, sizes: FULL }
      : { eyes: "shut", sizes: TIRED })),
    calls ? soundWave(262, 150, 372, 150, t, 7) : "",
    !calls && awake < 0.3 ? zzz : "",
    at(190, 84, 0.62, bubble(0, 0, 230, "Hey Genie", Math.min(ease(1, 1.3, t), 1 - ease(2.7, 2.9, t)))),
    at(330, 78, 0.62, bubble(0, 0, 330, "Hi! Hungry?", Math.min(ease(3, 3.3, t), 1 - ease(5.3, 5.5, t)), LEMON)),
  ].join("");
}

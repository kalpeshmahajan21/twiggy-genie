import { bubble, ease, fill, genie, INK, LEMON, line, man, mix, plate, RIDER, soundWave, at, woman } from "./film_drawings.js";

// The opening film: 16 seconds, and one function of time. filmAt(t) gives the whole picture for second t, so there is nothing to remember.
export const END = 16;
const FLOOR = 760;
const SCREEN = "M622,290a34,34 0 0 1 34,-34H944a34,34 0 0 1 34,34V640a34,34 0 0 1 -34,34H656a34,34 0 0 1 -34,-34z";

const CAPTIONS = [ // [from, to, words]
  [0.9, 3, "Welcome to CraveGenie"],
  [3.6, 8.9, "Say what you crave"],
  [9.1, 11.6, "Genie finds it. You say yes."],
  [11.8, END, "And it is on its way"],
];

// A phone cannot show all three at once, so the camera moves from one to the other: [second, x]
const CAMERA = [[0, 800], [3.8, 800], [5, 335], [7.2, 335], [7.9, 1300], [8.9, 1300], [9.5, 800], [11.7, 800], [12.5, 350], [13.05, 350], [13.6, 1210], [15.9, 1240]];

function cameraX(t) {
  const next = CAMERA.findIndex(([second]) => second > t);
  if (next < 1) return 800;
  const [[from, x0], [to, x1]] = CAMERA.slice(next - 1, next + 1);
  return mix(x0, x1, ease(from, to, t));
}

const between = (from, to, t) => t > from && t < to;
const comesAndGoes = (from, to, t) => Math.min(ease(from, from + 0.4, t), 1 - ease(to - 0.3, to, t)); // 0, then 1, then 0

function genieAt(t, isListening) {
  const walked = ease(0, 2.2, t);
  const shrunk = ease(3, 3.9, t); // she walks in large, then she is small inside the screen
  const found = comesAndGoes(9, 11.9, t);
  const isHappy = t > 12.8;
  const arms = isHappy ? "up" : isListening ? "ear" : between(1.9, 3, t) ? "wave" : "down";
  const drawing = genie({
    arms,
    eyes: isHappy ? "joy" : isListening ? "side" : "open",
    mouth: isHappy ? "open" : between(9.1, 11.4, t) ? "talk" : "smile",
    talk: Math.abs(Math.sin(t * 12)),
    step: walked > 0 && walked < 1 ? Math.sin(t * 11) : 0,
    sizes: Array.from({ length: 8 }, (_, i) => (isListening ? 0.55 + 0.5 * Math.abs(Math.sin(t * 7 + i * 1.3)) : 1)),
    shadow: shrunk < 1,
  });
  return at(mix(-260, 800, walked), mix(FLOOR, 650, shrunk), mix(1.72, 0.94, shrunk) * (1 - found * 0.4), drawing);
}

function dishesAt(t) {
  const found = comesAndGoes(9, 11.9, t);
  if (found <= 0) return "";
  const prices = `<g opacity="${found}" font-size="27" text-anchor="middle" fill="${INK}"><text x="712" y="402">₹286</text><text x="888" y="402">₹184</text></g>`;
  return plate(712, 336, 0.68 * found, 0, found) + plate(888, 336, 0.68 * found, 1, found) + prices;
}

function riderAt(t, from, to, x0, x1) {
  const way = ease(from, to, t);
  if (way <= 0 || way >= 1) return "";
  return `<g transform="translate(${mix(x0, x1, way)} ${FLOOR + 4}) scale(${x1 < x0 ? -1.7 : 1.7} 1.7)" opacity="${1 - ease(0.85, 1, way)}">${RIDER}</g>`;
}

// Returns {drawing, viewBox, fit, caption, captionShown}
export function filmAt(t, width, height) {
  const isTall = width / height < 0.95;
  const second = isTall ? [13.3, 14.6] : [11.8, 13.3]; // the ride of the second scooter. On a phone it waits for the camera
  const screen = ease(3.3, 4.6, t);
  const drawn = ease(3.9, 5.4, t); // the lines of the people, then their colours
  const filled = ease(5, 5.7, t);
  const [sheSpeaks, heSpeaks] = [between(5.8, 7.3, t), between(7.5, 8.9, t)];
  const mouth = 0.3 + 0.7 * Math.abs(Math.sin(t * 13));
  const drawing = [
    `<path d="M-900,${FLOOR}H2500" stroke="${INK}" stroke-width="6" opacity="${ease(3.3, 4.2, t)}"/>`,
    at(205, FLOOR, 1, woman(drawn, filled, sheSpeaks ? mouth : 0, t > 12.9)),
    line("M1090,602H1256M1112,602V760M1234,602V760", drawn), // his table
    at(1410, FLOOR, 1, man(drawn, filled, heSpeaks ? mouth : 0, t > second[1])),
    fill(SCREEN, "#fff6c9", screen) + line(SCREEN, screen, 9) + line("M800,674V756M700,757H900", screen, 9),
    genieAt(t, sheSpeaks || heSpeaks),
    dishesAt(t),
    sheSpeaks ? soundWave(330, 425, 616, 425, t) : "",
    heSpeaks ? soundWave(1270, 430, 984, 450, t) : "",
    bubble(235, 300, 360, "One masala dosa", comesAndGoes(5.8, 9.2, t)),
    bubble(1375, 262, 330, "दो veg biryani", comesAndGoes(7.5, 9.2, t)),
    bubble(235, 300, 130, "Yes", comesAndGoes(10.3, 11.9, t), LEMON),
    bubble(1375, 262, 130, "हाँ", comesAndGoes(10.7, 11.9, t), LEMON),
    riderAt(t, 11.6, 13, 720, 560),
    riderAt(t, ...second, 880, 1130),
    plate(308, 548, 0.66, 0, ease(12.7, 13.2, t)), // the food is there
    plate(1173, 572, 0.8, 1, ease(second[1] - 0.2, second[1] + 0.3, t)),
  ].join("");

  const half = (330 * height) / width;
  const [from, to, caption] = CAPTIONS.find(([begin, end]) => t >= begin && t < end) ?? [0, 0, ""];
  return {
    drawing,
    viewBox: isTall ? `${cameraX(t) - 330} ${510 - half} 660 ${2 * half}` : "0 20 1600 810",
    fit: isTall ? "xMidYMid meet" : "xMidYMax meet",
    caption,
    captionShown: caption ? ease(from, from + 0.4, t) * (to < END ? 1 - ease(to - 0.3, to, t) : 1) : 0,
  };
}

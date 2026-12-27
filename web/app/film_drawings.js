// The people, the dishes and Genie of the opening film, as SVG text. The floor is at y = 0.
// It is text and not React, because the film draws everything again for every picture.
export const INK = "#17181a";
export const LEMON = "#ffd91f";
const SHADE = "#eebb00";

// ---------- Movement ----------

// 0 before the second "from", 1 after "to", and a soft way between them
export function ease(from, to, t) {
  const part = Math.min(1, Math.max(0, (t - from) / (to - from)));
  return part < 0.5 ? 4 * part ** 3 : 1 - (-2 * part + 2) ** 3 / 2;
}
export const mix = (from, to, part) => from + (to - from) * part;
const pop = (part) => (part <= 0 ? 0 : part >= 1 ? 1 : 1 + 2.2 * (part - 1) ** 3 + 1.2 * (part - 1) ** 2); // a little too big, then right

// ---------- Pencil ----------

// drawn: how much of the line is there, from 0 to 1
export const line = (path, drawn, width = 6) => (drawn <= 0 ? "" :
  `<path d="${path}" pathLength="1" stroke-dasharray="1.01 1" stroke-dashoffset="${1 - drawn}" fill="none" stroke="${INK}" stroke-width="${width}" stroke-linecap="round" stroke-linejoin="round"/>`);
export const fill = (path, colour, filled) => `<path d="${path}" fill="${colour}" opacity="${filled}"/>`;
export const at = (x, y, size, drawing) => `<g transform="translate(${x} ${y}) scale(${size})">${drawing}</g>`;

// ---------- The people ----------
//  drawn: their lines, filled: their colours, talk: how open the mouth is

// She sits at a desk with a laptop.
export function woman(drawn, filled, talk, isHappy) {
  const body = "M-62,-170C-70,-250 -40,-292 2,-292C40,-292 58,-262 56,-222L50,-166Z";
  const hair = "M-50,-352C-60,-412 -20,-436 10,-430C46,-426 58,-398 52,-372C40,-390 16,-394 -6,-388C-12,-362 -18,-340 -30,-318C-44,-322 -50,-336 -50,-352Z";
  const face = "M-26,-344C-26,-384 44,-396 48,-352C50,-316 32,-300 10,-300C-12,-300 -26,-318 -26,-344Z";
  return fill(face, "#fff", filled)
    + fill(body, LEMON, filled)
    + fill(hair, INK, filled)
    + `<circle cx="-46" cy="-428" r="22" fill="${INK}" opacity="${filled}"/>`
    + line(face, drawn)
    + line(body, drawn)
    + line(hair, drawn)
    + line("M-56,-170C-20,-160 60,-168 84,-150L92,-4M92,-4h34M-50,-168C-56,-140 -40,-132 -10,-130L48,-128L50,-4M50,-4h34", drawn)
    + line("M-92,-124H20M-36,-124V0M-70,0H0", drawn)
    + line("M70,-186H330M100,-186V0M310,-186V0", drawn)
    + fill("M170,-192L206,-300H322L286,-192Z", "#fff", filled)
    + line("M150,-190H290L324,-300H206L170,-192", drawn)
    + line("M8,-262C22,-214 60,-200 96,-206L150,-200", filled, 26)
    + (filled ? `<path d="M8,-262C22,-214 60,-200 96,-206L128,-203" stroke="${LEMON}" stroke-width="15" fill="none" stroke-linecap="round" opacity="${filled}"/><path d="M130,-203L150,-200" stroke="#fff" stroke-width="15" stroke-linecap="round" opacity="${filled}"/>` : "")
    + (filled ? `<g opacity="${filled}"><circle cx="18" cy="-354" r="4.5" fill="${INK}"/><circle cx="38" cy="-355" r="4.5" fill="${INK}"/>${talk > 0 ? `<ellipse cx="30" cy="-328" rx="8" ry="${3 + talk * 8}" fill="${INK}"/>` : `<path d="M20,-331q9,${isHappy ? 12 : 7} 18,0" stroke="${INK}" stroke-width="5" fill="none" stroke-linecap="round"/>`}</g>` : "")}

// He stands with a phone and looks to the left.
export function man(drawn, filled, talk, isHappy) {
  const body = "M-52,-190C-60,-274 -44,-322 4,-324C48,-324 62,-282 58,-190Z";
  const face = "M-50,-388C-52,-426 -20,-440 6,-438C36,-434 42,-404 38,-378C34,-346 14,-334 -8,-334C-34,-336 -48,-356 -50,-388Z";
  const hair = "M-50,-404C-58,-452 -8,-474 26,-460C56,-448 56,-406 40,-376C30,-388 32,-402 24,-414C2,-406 -28,-406 -50,-404Z";
  return fill(face, "#fff", filled)
    + fill(body, "#fff", filled)
    + fill(hair, INK, filled)
    + fill("M-50,-190H58L52,-4H16L4,-138L-10,-4H-46Z", INK, filled)
    + line(face, drawn)
    + line(body, drawn)
    + line(hair, drawn)
    + line("M-50,-190L-46,-4M58,-190L52,-4M4,-138L-10,-4M4,-138L16,-4M-46,-4h-28M52,-4H-10", drawn)
    + `<g opacity="${filled}">${[0, 1, 2].map((i) => `<path d="${["M-47,-292H50","M-54,-258H57","M-54,-224H58"][i]}" stroke="${LEMON}" stroke-width="15"/>`).join("")}</g>`
    + line(body, drawn)
    + line("M30,-288C40,-226 -20,-216 -84,-268", filled, 27)
    + (filled ? `<path d="M30,-288C40,-226 -20,-216 -84,-268" stroke="#fff" stroke-width="15" fill="none" stroke-linecap="round" opacity="${filled}"/>` : "")
    + fill("M-114,-326L-82,-334L-70,-262L-102,-254Z", LEMON, filled)
    + line("M-114,-326L-82,-334L-70,-262L-102,-254Z", drawn)
    + (filled ? `<g opacity="${filled}"><circle cx="-36" cy="-386" r="4.5" fill="${INK}"/><circle cx="-14" cy="-386" r="4.5" fill="${INK}"/>${talk > 0 ? `<ellipse cx="-26" cy="-360" rx="8" ry="${3 + talk * 8}" fill="${INK}"/>` : `<path d="M-35,-363q9,${isHappy ? 12 : 7} 18,0" stroke="${INK}" stroke-width="5" fill="none" stroke-linecap="round"/>`}</g>` : "")}

// ---------- Things ----------

// A speech bubble. x and y: where its point starts
export const bubble = (x, y, width, text, k, colour = "#fff") => (k <= 0 ? "" : at(x, y, pop(k),
  `<path d="M${-width / 2 + 26},-88H${width / 2 - 26}a26,26 0 0 1 26,26V-26a26,26 0 0 1 -26,26H16L0,26L-16,0H${-width / 2 + 26}a26,26 0 0 1 -26,-26V-62a26,26 0 0 1 26,-26z" fill="${colour}" stroke="${INK}" stroke-width="6" stroke-linejoin="round"/>
  <text y="-32" text-anchor="middle" font-size="33" fill="${INK}">${text}</text>`));

// Seven lemon lines run from one place to another, like a voice.
export const soundWave = (x0, y0, x1, y1, t, width = 12) => Array.from({ length: 7 }, (_, i) => {
  const way = (t * 0.9 + i / 7) % 1;
  const height = (10 + 22 * Math.abs(Math.sin(i * 1.7 + t * 9))) * Math.sin(way * Math.PI);
  return `<path d="M${mix(x0, x1, way)},${mix(y0, y1, way) - height}v${2 * height}" stroke="${LEMON}" stroke-width="${width}" stroke-linecap="round"/>`;
}).join("");

const FOOD = [
  '<path d="M10 62L74 24c8-4 16 6 10 13L24 76c-9 5-19-7-14-14zM20 58c4 2 6 6 5 11M36 48c4 2 6 6 5 11M52 39c4 2 6 6 5 11"/>', // a dosa
  '<path d="M14 46h72c0 22-14 36-36 36S14 68 14 46zM22 46c4-14 14-18 28-18s24 4 28 18M34 38l3 3M48 34l3 3M62 39l3 3M40 88h20"/>', // a bowl of rice
];
export const plate = (x, y, size, food, k) => (k <= 0 ? "" : at(x, y, size * pop(k),
  `<ellipse cy="30" rx="92" ry="17" fill="#fff" stroke="${INK}" stroke-width="5"/><g transform="translate(-68 -56) scale(1.36 1.08)" fill="${LEMON}" stroke="${INK}" stroke-width="4.5" stroke-linejoin="round" stroke-linecap="round">${FOOD[food]}</g>`));

export const RIDER = `<circle cx="-29" cy="-12" r="13" fill="${INK}"/><circle cx="-29" cy="-12" r="5" fill="#fff"/><circle cx="31" cy="-12" r="13" fill="${INK}"/><circle cx="31" cy="-12" r="5" fill="#fff"/><path d="M-46,-24C-44,-38 -30,-40 -16,-39L-8,-24H12L22,-54L30,-56L34,-26C27,-29 19,-23 17,-14H-14C-15,-26 -34,-31 -46,-24Z" fill="${INK}"/><path d="M22,-54L32,-60M30,-60h8" stroke="${INK}" stroke-width="5" stroke-linecap="round"/><path d="M-10,-40L10,-38L8,-18" stroke="#4a4d52" stroke-width="11" fill="none" stroke-linecap="round" stroke-linejoin="round"/><path d="M-10,-42C-12,-60 -8,-72 0,-74C8,-73 10,-62 6,-42Z" fill="${LEMON}"/><path d="M2,-66L18,-54L28,-59" stroke="${LEMON}" stroke-width="8" fill="none" stroke-linecap="round" stroke-linejoin="round"/><rect x="-48" y="-78" width="36" height="38" rx="6" fill="${LEMON}" stroke="${INK}" stroke-width="3"/><circle cx="4" cy="-86" r="12" fill="#fff" stroke="${INK}" stroke-width="3"/><path d="M-10,-84C-11,-102 17,-104 18,-87L8,-88C6,-84 -4,-82 -10,-84Z" fill="${INK}"/>`;

// ---------- Genie, see also genie.js ----------

const BODY='M0,-262C16,-262 19,-250 24,-241C70,-230 88,-186 95,-130C104,-66 96,-12 48,-10L-48,-10C-96,-12 -104,-66 -95,-130C-88,-186 -70,-230 -24,-241C-19,-250 -16,-262 0,-262Z';
const LEFT = "M-80,-120C-112,-108 -124,-84 -122,-64";
const ARMS = {
  down: [LEFT, "M80,-120C112,-108 124,-84 122,-64"],
  wave: [LEFT, "M76,-122C116,-128 128,-158 126,-190"],
  ear: [LEFT, "M78,-116C124,-122 128,-158 104,-182"],
  up: ["M-76,-122C-116,-130 -128,-160 -124,-192", "M76,-122C116,-130 128,-160 124,-192"],
};
const pen = `stroke="${INK}" stroke-width="4.5" stroke-linecap="round" fill="none"`;
const EYES = {
  open: (x) => `<ellipse cx="${x}" cy="-190" rx="5.5" ry="8" fill="${INK}"/>`,
  side: (x) => `<ellipse cx="${x + 5}" cy="-194" rx="5.5" ry="8" fill="${INK}"/>`,
  shut: (x) => `<path d="M${x - 8},-191q8,7 16,0" ${pen}/>`,
  joy: (x) => `<path d="M${x - 8},-186q8,-11 16,0" ${pen}/>`,
};
const MOUTHS = {
  smile: () => `<path d="M-9,-171q9,8 18,0" ${pen}/>`,
  open: () => `<path d="M-11,-174h22q0,15 -11,15q-11,0 -11,-15z" fill="${INK}"/>`,
  talk: (talk) => `<path d="M-10,-172q10,${-1 - talk * 2} 20,0q-1,${5 + talk * 15} -10,${5 + talk * 15}q-9,0 -10,${-5 - talk * 15}z" fill="${INK}"/>`,
};

// The lemon slice on her belly. sizes: how long each of the 8 pieces is
export const slice = (r, sizes) => `<circle r="${r}" fill="${LEMON}"/><circle r="${r * 0.93}" fill="#fffbe2"/>${sizes.map((size, i) => {
  const long = 0.84 * size;
  const piece = `M0,${-r * 0.13}L${r * 0.32 * long},${-r * (long - 0.14)}Q${r * 0.3 * long},${-r * long} 0,${-r * long}Q${-r * 0.3 * long},${-r * long} ${-r * 0.32 * long},${-r * (long - 0.14)}Z`;
  return `<path transform="rotate(${i * 45})" d="${piece}" fill="#ffcf00"/>`;
}).join("")}`;

// step: which foot is up while she walks, -1 to 1
export function genie({ arms = "down", eyes = "open", mouth = "smile", talk = 0, step = 0, sizes, shadow = true }) {
  const limb = (path) => `<path d="${path}" stroke="#f7c800" stroke-width="38" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`;
  const foot = (x, up) => `<path d="M${x + step * 9},${-22 - Math.max(0, up) * 15}v10" stroke="${SHADE}" stroke-width="50" stroke-linecap="round"/>`;
  return `${shadow ? `<ellipse cx="6" cy="2" rx="108" ry="12" fill="${INK}" opacity=".1"/>` : ""}<g transform="skewX(${step * 1.5})">
    ${ARMS[arms].map(limb).join("")}${foot(-44, step)}${foot(44, -step)}
    <path d="M4,-256C10,-284 34,-292 52,-284C48,-264 28,-252 4,-256Z" fill="${SHADE}"/><path d="${BODY}" fill="${LEMON}"/>
    <clipPath id="film-body"><path d="${BODY}"/></clipPath>
    <path clip-path="url(#film-body)" d="M130,-250V20H-110V-44C-60,-20 40,-20 66,-64C86,-98 84,-168 66,-232Z" fill="${SHADE}" opacity=".5"/>
    ${EYES[eyes](-21)}${EYES[eyes](21)}${MOUTHS[mouth](talk)}
    <g transform="translate(0 -84)"><circle r="59" cy="3" fill="${SHADE}" opacity=".5"/>${slice(58, sizes)}</g></g>`;
}

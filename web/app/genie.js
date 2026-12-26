import { useId } from "react";

// Genie, the lemon. Drawn in code: one colour and one shade. The floor is at y = 0.
// The slice on the belly is also the logo and the voice light: its 8 pieces grow with --a0 to --a7 (see voice_light.js).
const LEMON = "#ffd91f";
const SHADE = "#eebb00";
const PITH = "#fffbe2";
const INK = "#17181a";
const PALE = "#f3ecc4";
const BODY = "M0,-262C16,-262 19,-250 24,-241C70,-230 88,-186 95,-130C104,-66 96,-12 48,-10L-48,-10C-96,-12 -104,-66 -95,-130C-88,-186 -70,-230 -24,-241C-19,-250 -16,-262 0,-262Z";

const LEFT = "M-80,-120C-112,-108 -124,-84 -122,-64";
const RIGHT = "M80,-120C112,-108 124,-84 122,-64";
const ARMS = {
  down: [LEFT, RIGHT],
  wave: [LEFT, "M76,-122C116,-128 128,-158 126,-190"],
  ear: [LEFT, "M78,-116C124,-122 128,-158 104,-182"],
  stop: [LEFT, "M76,-122C110,-122 122,-150 122,-198"],
  carry: ["M-80,-120C-116,-104 -112,-70 -84,-58", "M80,-120C116,-104 112,-70 84,-58"],
  up: ["M-76,-122C-116,-130 -128,-160 -124,-192", "M76,-122C116,-130 128,-160 124,-192"],
};

const MOODS = {
  rest: { arms: "down", eyes: "shut", mouth: "flat" },
  hello: { arms: "wave", eyes: "open", mouth: "smile" },
  listen: { arms: "ear", eyes: "side", mouth: "smile" },
  think: { arms: "down", eyes: "side", mouth: "flat" },
  speak: { arms: "down", eyes: "open", mouth: "talk" },
  stop: { arms: "stop", eyes: "angry", mouth: "sad" },
  done: { arms: "up", eyes: "joy", mouth: "open" },
  carry: { arms: "carry", eyes: "open", mouth: "smile" }, // brings the food on the map
};

const line = { stroke: INK, strokeWidth: 4.5, strokeLinecap: "round", fill: "none" };

function Eye({ kind, x }) {
  if (kind === "shut") return <path d={`M${x - 8},-189q8,7 16,0`} {...line} />;
  if (kind === "joy") return <path d={`M${x - 8},-186q8,-11 16,0`} {...line} />;
  if (kind === "side") return <ellipse cx={x + 5} cy="-194" rx="5.5" ry="8" fill={INK} />;
  if (kind === "angry") {
    return (
      <>
        <ellipse cx={x} cy="-188" rx="5.5" ry="7" fill={INK} />
        <path d={`M${x - 9},${x < 0 ? -206 : -200}l18,${x < 0 ? 6 : -6}`} {...line} />
      </>
    );
  }
  return <ellipse cx={x} cy="-190" rx="5.5" ry="8" fill={INK} />;
}

const smile = <path d="M-9,-171q9,8 18,0" {...line} />;
const open = <path d="M-11,-174h22q0,15 -11,15q-11,0 -11,-15z" fill={INK} />;
const MOUTHS = {
  smile,
  open,
  flat: <path d="M-6,-170h12" {...line} />,
  sad: <path d="M-8,-167q8,-7 16,0" {...line} />,
  // Both are there. --mouth is the loudness of her voice: it opens one and hides the other
  talk: <><g className="mouth-closed">{smile}</g><g className="mouth-open">{open}</g></>,
};

// The lemon slice with radius r. filled: how many of the 8 pieces have their colour.
export function Slice({ r, filled = 8, rim = LEMON }) {
  const piece = `M0,${-r * 0.13}L${r * 0.27},${-r * 0.7}Q${r * 0.25},${-r * 0.84} 0,${-r * 0.84}Q${-r * 0.25},${-r * 0.84} ${-r * 0.27},${-r * 0.7}Z`;
  return (
    <>
      <circle r={r} fill={rim} />
      <circle r={r * 0.93} fill={PITH} />
      <g className="slice">
        {Array.from({ length: 8 }, (_, i) => {
          const colour = i < filled ? "#ffcf00" : PALE;
          return (
            <g key={i} transform={`rotate(${i * 45})`}>
              <path className="piece" style={{ "--a": `var(--a${i}, 1)` }} d={piece} fill={colour} stroke={colour} strokeWidth={r * 0.05} strokeLinejoin="round" />
            </g>
          );
        })}
      </g>
    </>
  );
}

export function Logo({ size = 30 }) {
  return <svg width={size} height={size} viewBox="-50 -50 100 100" aria-hidden="true"><Slice r={50} /></svg>;
}

// The feet, the face and the mouth move with the CSS variables --step, --look and --mouth. place is for the svg element.
export default function Genie({ mood = "hello", ...place }) {
  const shape = useId();
  const { arms, eyes, mouth } = MOODS[mood];
  const [left, right] = ARMS[arms];
  const limb = { stroke: "#f7c800", strokeWidth: 38, strokeLinecap: "round", strokeLinejoin: "round", fill: "none" };
  return (
    <svg className={`genie ${mood}`} viewBox="-150 -296 300 312" aria-hidden="true" {...place}>
      <clipPath id={shape}><path d={BODY} /></clipPath>
      <ellipse cx="6" cy="2" rx="108" ry="12" fill={INK} opacity=".1" />
      <g className="genie-body">
        <path d={left} {...limb} />
        <path d={right} {...limb} />
        <g stroke={SHADE} strokeWidth="50" strokeLinecap="round"><path className="foot-left" d="M-44,-22v10" /><path className="foot-right" d="M44,-22v10" /></g>
        <path d="M4,-256C10,-284 34,-292 52,-284C48,-264 28,-252 4,-256Z" fill={SHADE} />
        <path d={BODY} fill={LEMON} />
        <g clipPath={`url(#${shape})`}>
          <path d="M130,-250V20H-110V-44C-60,-20 40,-20 66,-64C86,-98 84,-168 66,-232Z" fill={SHADE} opacity=".5" />
        </g>
        <g className="face">
          <g className="eyes"><Eye kind={eyes} x={-21} /><Eye kind={eyes} x={21} /></g>
          {MOUTHS[mouth]}
        </g>
        <g transform="translate(0 -84)">
          <circle r="59" cy="3" fill={SHADE} opacity=".5" />
          <Slice r={58} filled={mood === "think" ? 5 : 8} />
        </g>
        {mood === "carry" && ( // the bag with the food
          <g transform="translate(0 -34)">
            <path d="M-40,-52h80l6,72h-92z" fill="#fff" />
            <path d="M-14,-52c0,-20 28,-20 28,0" stroke={INK} strokeWidth="5" fill="none" />
            <g transform="translate(0 -12)"><Slice r={17} /></g>
          </g>
        )}
      </g>
      {mood === "rest" && <g className="zzz" fill={INK}><text x="78" y="-248">z</text><text x="102" y="-272" fontSize="30">z</text></g>}
    </svg>
  );
}

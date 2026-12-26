import { Slice } from "./genie";

const INK = "#17181a";
const LEMON = "#ffd91f";
const round = { fill: "none", strokeLinecap: "round", strokeLinejoin: "round" };

function Wheel({ x }) {
  return <><circle cx={x} cy="-12" r="13" fill={INK} /><circle cx={x} cy="-12" r="5" fill="#fff" /></>;
}

// The rider on a scooter with the food in a lemon box. The road is at y = 0. He looks to the right, and left turns him around.
export default function Rider({ left }) {
  return (
    <g transform={`scale(${left ? -0.62 : 0.62},0.62)`}>
      <ellipse cx="0" cy="3" rx="46" ry="6" fill={INK} opacity=".14" />
      <Wheel x={-29} />
      <Wheel x={31} />
      <path d="M-46,-24C-44,-38 -30,-40 -16,-39L-8,-24H12L22,-54L30,-56L34,-26C27,-29 19,-23 17,-14H-14C-15,-26 -34,-31 -46,-24Z" fill={INK} />
      <path d="M22,-54L32,-60M30,-60h8" stroke={INK} strokeWidth="5" {...round} />
      <path d="M-10,-40L10,-38L8,-18" stroke="#4a4d52" strokeWidth="11" {...round} />
      <path d="M-10,-42C-12,-60 -8,-72 0,-74C8,-73 10,-62 6,-42Z" fill={LEMON} />
      <path d="M2,-66L18,-54L28,-59" stroke={LEMON} strokeWidth="8" {...round} />
      <rect x="-46" y="-76" width="34" height="36" rx="6" fill={LEMON} stroke="#fff" strokeWidth="3" />
      <g transform="translate(-29 -58)"><Slice r={10} /></g>
      <circle cx="4" cy="-86" r="12" fill="#c98f62" />
      <path d="M-10,-84C-11,-102 17,-104 18,-87L8,-88C6,-84 -4,-82 -10,-84Z" fill={INK} />
    </g>
  );
}

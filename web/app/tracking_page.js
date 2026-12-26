import { useEffect, useRef, useState } from "react";
import Rider from "./rider";
import { beside, BLOCK, facesLeft, kmBetween, minutesLeft, nameBeside, placeOn, riderStart, rideTo, shareOfWay, stepStates, streets } from "./tracking";

const TILT = "skewY(-9) skewX(7)"; // the whole town is drawn a little from the side
const time = (at) => new Date(at).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });

// Where a point of the town is on the screen, after the tilt
function tilt({ x, y }) {
  const right = x + y * Math.tan((7 * Math.PI) / 180);
  return { x: right, y: y + right * Math.tan((-9 * Math.PI) / 180) };
}
const line = (points) => points.map((point) => `${point.x},${point.y}`).join(" ");

const isStill = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const INTRO = 2.6; // seconds. First the pins, then the road (style.css), then the rider, and only then he moves
const PREVIEW = 10; // seconds

// Where the rider is drawn. real is the place from our server. The preview is only a drawing and then he goes back there.
function useRide(real, preview, onPreviewEnd) {
  const [share, setShare] = useState(0);
  const drawn = useRef(0);
  const isNew = useRef(true);
  useEffect(() => {
    if (isStill()) return setShare(real);
    const from = preview ? 0 : drawn.current;
    const [wait, duration] = preview ? [0, PREVIEW] : isNew.current ? [INTRO, 1.5] : [0, 5];
    const begin = performance.now();
    let frame = requestAnimationFrame(function draw(now) {
      const seconds = (now - begin) / 1000 - wait;
      if (seconds > 0) isNew.current = false;
      drawn.current = rideTo(from, preview ? 1 : real, seconds, duration);
      setShare(drawn.current);
      if (seconds < duration) frame = requestAnimationFrame(draw);
      else if (preview) {
        drawn.current = real;
        setShare(real);
        onPreviewEnd();
      }
    });
    return () => cancelAnimationFrame(frame);
  }, [preview || real, preview]); // news from the server does not start the preview again
  return share;
}

// end: this end of the road. next: the corner after it.
function Pin({ end, next, name, children }) {
  const at = tilt(beside(end, next));
  const { anchor } = nameBeside(end, next, name);
  return (
    <g className="pin" transform={`translate(${at.x} ${at.y})`}>
      <path d="M0,0C-5,-9 -15,-16 -15,-27A15,15 0 0 1 15,-27C15,-16 5,-9 0,0Z" />
      {children}
      <text x={anchor === "end" ? 14 : -14} y="17" textAnchor={anchor}>{name}</text>
    </g>
  );
}

function Town({ order, preview, onPreviewEnd }) {
  const road = streets(order.map);
  const share = useRide(shareOfWay(order.map), preview, onPreviewEnd);
  const rider = placeOn(road, share);
  const lengthOf = (i) => Math.hypot(road[i + 1].x - road[i].x, road[i + 1].y - road[i].y);
  const all = road.slice(1).reduce((sum, _, i) => sum + lengthOf(i), 0);
  let walked = 0; // the corners that are already behind the rider
  const behind = road.filter((_, i) => (i ? (walked += lengthOf(i - 1)) : 0) <= share * all);
  const corners = road.map(tilt);
  const here = tilt(rider);
  const names = [nameBeside(road[0], road[1], order.restaurant), nameBeside(road.at(-1), road.at(-2), "Home")];
  const sides = [...names.flatMap(({ left, right, y }) => [tilt({ x: left, y }).x, tilt({ x: right, y }).x]), ...corners.map((c) => c.x)];
  const left = Math.min(...sides) - 40;
  const top = Math.min(...corners.map((c) => c.y)) - 90;
  const box = [left, top, Math.max(...sides) + 40 - left, Math.max(...corners.map((c) => c.y)) + 70 - top];
  return (
    <svg className="town" viewBox={box.join(" ")} role="img" aria-label="Map with the restaurant, your home and the rider with the food. It is simulated">
      <defs>
        <pattern id="streets" width={BLOCK.x} height={BLOCK.y} patternUnits="userSpaceOnUse" patternTransform={TILT}>
          <rect width={BLOCK.x} height={BLOCK.y} fill="#eceef0" />
          <path d={`M0,0H${BLOCK.x}M0,${BLOCK.y}H${BLOCK.x}M0,0V${BLOCK.y}M${BLOCK.x},0V${BLOCK.y}`} stroke="#fff" strokeWidth="13" />
          <path d={`M0,52H${BLOCK.x}M60,0V${BLOCK.y}`} stroke="#fff" strokeWidth="5" />
        </pattern>
        <mask id="drawn" maskUnits="userSpaceOnUse" x="-3000" y="-3000" width="6000" height="6000">
          <polyline className="road-drawn" points={line(corners)} pathLength="1" />
        </mask>
      </defs>
      <rect x="-3000" y="-3000" width="6000" height="6000" fill="url(#streets)" />
      <polyline points={line(corners)} className="road-left" mask="url(#drawn)" />
      {share > 0 && <polyline points={line([...behind.map(tilt), here])} className="road-done" />}
      <Pin end={road[0]} next={road[1]} name={order.restaurant}><path className="sign" d="M-4,-35v5a3,3 0 0 0 6,0v-5M-1,-35v16M6,-19v-16c-3,2 -3,8 0,9" /></Pin>
      <Pin end={road.at(-1)} next={road.at(-2)} name="Home"><path className="sign" d="M-8,-27L0,-34L8,-27M-5,-29v9h10v-9" /></Pin>
      <g transform={`translate(${here.x} ${here.y})`}><g className="rider"><Rider left={facesLeft(road, share)} /></g></g>
    </svg>
  );
}

// orders: everything we follow in this visit, oldest first. We show the newest one first.
export default function TrackingPage({ orders }) {
  const [now, setNow] = useState(() => Date.now());
  const [chosen, setChosen] = useState(null);
  const [preview, setPreview] = useState(false);
  useEffect(() => {
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 10000);
    return () => clearInterval(timer);
  }, [orders]);

  const order = orders.find((one) => one.id === chosen) ?? orders.at(-1);
  if (!order) return <div className="page-text"><h1>Tracking</h1><p>No order is on its way. When you order, the map comes here.</p></div>;
  if (!order.map) return <div className="page-text"><h1>Order cancelled</h1><p>{order.restaurant}, {order.id}</p></div>;
  const start = riderStart(order.steps, now);
  const states = stepStates(order.steps, now);
  const minutes = minutesLeft(order.steps, now);
  const km = kmBetween(order.map.rider, order.map.home);
  return (
    <>
      <Town key={order.id} order={order} preview={preview} onPreviewEnd={() => setPreview(false)} />
      <div className="track">
      {orders.length > 1 && (
        <div className="chips over-map" role="group" aria-label="Your orders">
          {orders.map((one) => <button key={one.id} aria-pressed={one === order} onClick={() => { setPreview(false); setChosen(one.id); }}>{one.restaurant}</button>)}
        </div>
      )}
      {preview && <p className="preview-sign" role="status">Preview</p>}
      <div className="track-card">
        <div className="stats">
          <span><b>{minutes ? `${minutes} min` : "Here"}</b><small className="grey">{minutes ? "to arrive" : "enjoy your food"}</small></span>
          <span><b>{km.toFixed(1)} km</b><small className="grey">away</small></span>
          <span><b>{order.rider_name}</b><small className="grey">demo rider</small></span>
        </div>
        {start && <p className="starts">Rider starts at {time(start)}</p>}
        <ol className="steps">
          {order.steps.map((step, i) => <li key={step.name} className={states[i]}><i /><b>{step.name}</b><small className="grey">{states[i] ? time(step.at) : "\u00a0"}</small></li>)}
        </ol>
        <div className="ends note">
          <p className="grey">The map and the rider are simulated.</p>
          <button className="ride-button" disabled={preview} onClick={() => setPreview(true)}>Preview the ride</button>
        </div>
      </div>
      </div>
    </>
  );
}

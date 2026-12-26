import { useEffect, useState } from "react";
import Genie from "./genie";
import { BLOCK, kmBetween, minutesLeft, placeOn, shareOfWay, stepStates, streets } from "./tracking";

const TILT = "skewY(-9) skewX(7)"; // the whole town is drawn a little from the side
const time = (at) => new Date(at).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });

// Where a point of the town is on the screen, after the tilt
function tilt({ x, y }) {
  const right = x + y * Math.tan((7 * Math.PI) / 180);
  return { x: right, y: y + right * Math.tan((-9 * Math.PI) / 180) };
}
const line = (points) => points.map((point) => `${point.x},${point.y}`).join(" ");

function Town({ order }) {
  const road = streets(order.map);
  const share = shareOfWay(order.map);
  const rider = placeOn(road, share);
  const lengthOf = (i) => Math.hypot(road[i + 1].x - road[i].x, road[i + 1].y - road[i].y);
  const all = road.slice(1).reduce((sum, _, i) => sum + lengthOf(i), 0);
  let walked = 0; // the corners that are already behind the rider
  const behind = road.filter((_, i) => (i ? (walked += lengthOf(i - 1)) : 0) <= share * all);
  const corners = road.map(tilt);
  const [start, end, here] = [corners[0], corners.at(-1), tilt(rider)];
  const left = Math.min(...corners.map((c) => c.x)) - 90;
  const top = Math.min(...corners.map((c) => c.y)) - 90;
  const box = [left, top, Math.max(...corners.map((c) => c.x)) + 90 - left, Math.max(...corners.map((c) => c.y)) + 70 - top];
  return (
    <svg className="town" viewBox={box.join(" ")} role="img" aria-label="Map with the restaurant, your home and Genie with the food. It is simulated">
      <defs>
        <pattern id="streets" width={BLOCK.x} height={BLOCK.y} patternUnits="userSpaceOnUse" patternTransform={TILT}>
          <rect width={BLOCK.x} height={BLOCK.y} fill="#eceef0" />
          <path d={`M0,0H${BLOCK.x}M0,${BLOCK.y}H${BLOCK.x}M0,0V${BLOCK.y}M${BLOCK.x},0V${BLOCK.y}`} stroke="#fff" strokeWidth="13" />
          <path d={`M0,52H${BLOCK.x}M60,0V${BLOCK.y}`} stroke="#fff" strokeWidth="5" />
        </pattern>
      </defs>
      <rect x="-3000" y="-3000" width="6000" height="6000" fill="url(#streets)" />
      <polyline points={line(corners)} className="road-left" />
      <polyline points={line([...behind.map(tilt), here])} className="road-done" />
      <circle cx={start.x} cy={start.y} r="8" fill="#fff" stroke="#17181a" strokeWidth="5" />
      <rect x={end.x - 13} y={end.y - 13} width="26" height="26" rx="7" fill="#17181a" /><circle cx={end.x} cy={end.y} r="4" fill="#fff" />
      <text x={start.x} y={start.y + 32}>{order.restaurant}</text>
      <text x={end.x} y={end.y - 24}>Home</text>
      <g className="rider" style={{ transform: `translate(${here.x}px, ${here.y}px)` }}><Genie mood="carry" x="-32" y="-60" width="64" height="66" /></g>
    </svg>
  );
}

// orders: everything we follow in this visit, oldest first. We show the newest one first.
export default function TrackingPage({ orders }) {
  const [now, setNow] = useState(() => Date.now());
  const [chosen, setChosen] = useState(null);
  useEffect(() => {
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 10000);
    return () => clearInterval(timer);
  }, [orders]);

  const order = orders.find((one) => one.id === chosen) ?? orders.at(-1);
  if (!order) return <div className="page-text"><h1>Tracking</h1><p>No order is on its way. When you order, the map comes here.</p></div>;
  if (!order.map) return <div className="page-text"><h1>Order cancelled</h1><p>{order.restaurant}, {order.id}</p></div>;
  const states = stepStates(order.steps, now);
  const minutes = minutesLeft(order.steps, now);
  const km = kmBetween(order.map.rider, order.map.home);
  return (
    <>
      <Town order={order} />
      {orders.length > 1 && (
        <div className="chips over-map" role="group" aria-label="Your orders">
          {orders.map((one) => <button key={one.id} aria-pressed={one === order} onClick={() => setChosen(one.id)}>{one.restaurant}</button>)}
        </div>
      )}
      <div className="track-card">
        <div className="stats">
          <span><b>{minutes ? `${minutes} min` : "Here"}</b><small className="grey">{minutes ? "to arrive" : "enjoy your food"}</small></span>
          <span><b>{km.toFixed(1)} km</b><small className="grey">away</small></span>
          <span><b>{order.rider_name}</b><small className="grey">demo rider</small></span>
        </div>
        <ol className="steps">
          {order.steps.map((step, i) => <li key={step.name} className={states[i]}><i /><b>{step.name}</b><small className="grey">{states[i] ? time(step.at) : "\u00a0"}</small></li>)}
        </ol>
        <p className="note grey">The map and the rider are simulated.</p>
      </div>
    </>
  );
}

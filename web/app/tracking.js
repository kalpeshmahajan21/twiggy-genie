// The numbers and the road of the tracking page. The rider is simulated on our server. Here we only draw where it is.

export function kmBetween(a, b) {
  const rad = Math.PI / 180;
  const narrow = Math.cos(((a.lat + b.lat) / 2) * rad); // a degree of longitude is shorter than one of latitude
  return 6371 * rad * Math.hypot(b.lat - a.lat, (b.lng - a.lng) * narrow);
}

// How much of the way is done, from 0 to 1
export function shareOfWay({ restaurant, home, rider }) {
  const all = kmBetween(restaurant, home);
  return all ? 1 - Math.min(1, kmBetween(rider, home) / all) : 1;
}

// The clock of a phone can be behind our server. An order that is here is always placed, so now is never before that.
const notBefore = (steps, now) => Math.max(now, new Date(steps[0].at));

export const minutesLeft = (steps, now) => Math.max(0, Math.ceil((new Date(steps.at(-1).at) - notBefore(steps, now)) / 60000));

// "done", "now" or "" for each of the four steps
export function stepStates(steps, now) {
  const begun = steps.filter((step) => new Date(step.at) <= notBefore(steps, now)).length;
  if (begun === steps.length) return steps.map(() => "done");
  return steps.map((_, i) => (i < begun - 1 ? "done" : i === begun - 1 ? "now" : ""));
}

// When the rider leaves the restaurant, or null when he has left. The time is from our server.
export const riderStart = (steps, now) => (notBefore(steps, now) < new Date(steps[2].at) ? steps[2].at : null);

// Where he is on the way (0 to 1) after so many seconds of a ride. Before 0 seconds he waits.
export const rideTo = (from, to, seconds, duration) => from + (to - from) * Math.min(1, Math.max(0, seconds / duration));

export const BLOCK = { x: 120, y: 104 }; // the size of one block of houses in the drawing

// A road along the streets: half of the way east or west, then north or south, then the rest. Real direction, simple streets.
export function streets({ restaurant, home }) {
  const east = (home.lng - restaurant.lng) * Math.cos((home.lat * Math.PI) / 180);
  const south = restaurant.lat - home.lat;
  const longest = Math.max(Math.abs(east), Math.abs(south)) || 1;
  let across = Math.round((east / longest) * 3);
  const down = Math.round((south / longest) * 2);
  if (!across && !down) across = 2; // the restaurant is next door
  const corner = Math.trunc(across / 2);
  const corners = [[0, 0], [corner, 0], [corner, down], [across, down]];
  return corners.filter(([x, y], i) => !i || x !== corners[i - 1][0] || y !== corners[i - 1][1]).map(([x, y]) => ({ x: x * BLOCK.x, y: y * BLOCK.y }));
}

// A pin stands on the pavement at the end of the road, so the rider never covers it. next is the corner after this end.
export const beside = (end, next) => ({ x: end.x + (next.x > end.x ? -66 : 66), y: end.y - 20 });

// The name of a pin goes away from the road, so neither the road nor the rider is ever on it. A letter is about 10 wide.
export function nameBeside(end, next, name) {
  const pin = beside(end, next);
  const width = 10 * name.length;
  return pin.x < end.x ? { left: pin.x + 14 - width, right: pin.x + 14, y: pin.y + 17, anchor: "end" } : { left: pin.x - 14, right: pin.x - 14 + width, y: pin.y + 17, anchor: "start" };
}

// The point of the road where this share of the way is done
export function placeOn(road, share) {
  const lengths = road.slice(1).map((point, i) => Math.hypot(point.x - road[i].x, point.y - road[i].y));
  let left = share * lengths.reduce((sum, length) => sum + length, 0);
  for (const [i, length] of lengths.entries()) {
    if (left <= length) {
      const part = left / length;
      return { x: road[i].x + part * (road[i + 1].x - road[i].x), y: road[i].y + part * (road[i + 1].y - road[i].y) };
    }
    left -= length;
  }
  return road.at(-1);
}

// Does the rider look to the left here? On a street that only goes down or up he looks to where he turned from or will turn to.
export function facesLeft(road, share) {
  const steps = road.slice(1).map((point, i) => ({ x: point.x - road[i].x, length: Math.hypot(point.x - road[i].x, point.y - road[i].y) }));
  let left = share * steps.reduce((sum, step) => sum + step.length, 0);
  let at = 0;
  while (at < steps.length - 1 && left > steps[at].length) left -= steps[at++].length;
  const across = steps.slice(0, at + 1).findLast((step) => step.x) ?? steps.slice(at).find((step) => step.x);
  return Boolean(across) && across.x < 0;
}

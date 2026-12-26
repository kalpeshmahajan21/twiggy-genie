// The Order page, the news about an order, and the rider on the map.
import assert from "node:assert/strict";
import { test } from "node:test";
import { billAfterAnswer, billAfterCart, isNews, payChoices, platesLine, waits, yesWord } from "../app/bill.js";
import { awayLine } from "../app/dish_sort.js";
import { beside, facesLeft, nameBeside, placeOn, rideTo, riderStart, streets } from "../app/tracking.js";

const BILL = { total: 572, items: [{ dish_id: "A", quantity: 2 }], eta_minutes: 30, wallet: null };
const EMPTY = { total: 0, items: [] };

test("after the yes the bill stays until Tracking is ready, but it cannot be ordered again", () => {
  const placed = billAfterCart(BILL, EMPTY, true);
  assert.equal(placed.total, 572);
  assert.equal(placed.placed, true);
  assert.equal(waits(placed), false);
});

test("a changed cart needs a new bill, also right after an order", () => {
  assert.equal(billAfterCart(BILL, { total: 572, items: BILL.items }, false), BILL);
  for (const [cart, justOrdered] of [[{ total: 900, items: BILL.items }, false], [{ total: 900, items: BILL.items }, true], [EMPTY, false]]) {
    const old = billAfterCart(BILL, cart, justOrdered);
    assert.equal(old.total, 572); // the page never becomes empty
    assert.equal(waits(old), false); // but nobody can order the old bill
    assert.equal(billAfterAnswer(old), null); // no new bill came
  }
  assert.equal(billAfterAnswer(BILL), BILL);
  assert.equal(billAfterCart(null, EMPTY, true), null);
});

test("news about an older order does not come between the bill and the yes", () => {
  assert.equal(isNews("ACCEPTED", BILL), false);
  assert.equal(isNews("ACCEPTED", null), true);
  assert.equal(isNews("ACCEPTED", { ...BILL, placed: true }), true);
  assert.equal(isNews("PLACED", null), false); // Genie said that herself
});

test("both ways to pay are always there", () => {
  const off = payChoices(null);
  assert.deepEqual(off.map(({ name, chosen }) => [name, chosen]), [["Demo wallet", false], ["Cash on delivery", true]]);
  assert.match(off[0].note, /off/);
  assert.equal(off[0].turnOn, true);
  const on = payChoices({ payment: "wallet", balance: 2000, balance_after: 1428, enough: true });
  assert.deepEqual(on.map(({ chosen }) => chosen), [true, false]);
  assert.equal(on[0].note, "₹2,000 now, ₹1,428 after");
  assert.equal(on[0].turnOn, false);
});

test("the line under the dish says how many and how long", () => {
  assert.equal(platesLine(2, 30), "2 plates, about 30 min");
  assert.equal(platesLine(1, 25), "1 plate, about 25 min");
  assert.equal(platesLine(3, null), "3 plates");
  assert.equal(platesLine(2, 30, 3.2), "2 plates, about 30 min, 3.2 km");
});

test("the rider looks to the left when he rides to the left", () => {
  const west = [{ x: 0, y: 0 }, { x: -120, y: 0 }, { x: -120, y: 208 }, { x: -240, y: 208 }];
  for (const share of [0, 0.1, 0.5, 0.9, 1]) assert.equal(facesLeft(west, share), true); // also on the street that goes down
  assert.equal(facesLeft(west.map(({ x, y }) => ({ x: -x, y })), 0.5), false);
  assert.equal(facesLeft([{ x: 0, y: 0 }, { x: 0, y: 104 }, { x: -120, y: 104 }], 0), true); // down first: he already looks to where he turns
  assert.equal(facesLeft([{ x: 0, y: 0 }, { x: 0, y: 104 }], 0.5), false);
});

test("a result card says minutes and km", () => {
  assert.equal(awayLine({ eta_minutes: 29, km: 3.2 }), "29 min, 3.2 km");
  assert.equal(awayLine({ eta_minutes: 29 }), "29 min");
});

test("the word for yes is in the language of the chat", () => {
  assert.equal(yesWord("Total ₹272. Shall I place the order?"), "yes");
  assert.equal(yesWord("Total ₹272 hai. Order kar doon?"), "haan");
  assert.equal(yesWord("Total ₹272 है। Order कर दूँ?"), "हाँ");
});

const at = (minutes) => new Date(Date.UTC(2026, 11, 26, 15, minutes)).toISOString();
const STEPS = [{ at: at(0) }, { at: at(2) }, { at: at(20) }, { at: at(35) }];

test("before the food is ready the page says when the rider starts, with the time of our server", () => {
  assert.equal(riderStart(STEPS, new Date(at(5))), at(20));
  assert.equal(riderStart(STEPS, new Date(at(-9))), at(20)); // the clock of the phone is behind
  assert.equal(riderStart(STEPS, new Date(at(21))), null);
});

test("the rider waits at the start, then rides to the place, and never past it", () => {
  assert.equal(rideTo(0, 0.5, -1, 10), 0);
  assert.equal(rideTo(0, 0.5, 5, 10), 0.25);
  assert.equal(rideTo(0.2, 0.5, 99, 10), 0.5);
});

test("a pin stands beside its end of the road, never on it", () => {
  assert.ok(beside({ x: 0, y: 0 }, { x: 120, y: 0 }).x < 0);
  assert.ok(beside({ x: 0, y: 0 }, { x: -120, y: 0 }).x > 0);
  assert.notEqual(beside({ x: 0, y: 0 }, { x: 0, y: 104 }).x, 0);
});

test("in every direction neither the rider nor the road is on the name of the restaurant or of home", () => {
  const name = "Tadka Junction 29";
  for (const [lat, lng] of [[0, 1], [0, -1], [1, 0], [-1, 0], [1, 1], [1, -1], [-1, 1], [-1, -1], [1, 0.2], [-1, -0.2], [0.2, 1]]) {
    const road = streets({ restaurant: { lat: 18.5, lng: 73.8 }, home: { lat: 18.5 + lat / 50, lng: 73.8 + lng / 50 } });
    for (const [end, next] of [[road[0], road[1]], [road.at(-1), road.at(-2)]]) {
      const { left, right, y } = nameBeside(end, next, name);
      assert.ok(right - left > 100);
      for (let share = 0; share <= 1; share += 0.01) { // he is 58 wide and 110 high, and his wheels are on the road
        const rider = placeOn(road, share);
        const touches = rider.x + 29 > left && rider.x - 29 < right && rider.y + 5 > y - 14 && rider.y - 110 < y + 5;
        assert.equal(touches, false, `to ${lat}, ${lng}, share ${share}`);
      }
    }
  }
});

import assert from "node:assert/strict";
import { test } from "node:test";
import { createOrderFollower } from "../app/order_updates.js";

const settle = () => new Promise((resolve) => setTimeout(resolve, 0));
const update = (id, status) => ({ type: "order", id, status, text: `${id} ${status}`, order: { id, status, total: 100 } });

// A fake server: the test sends the events and ends or cuts each connection.
function setup() {
  const shown = [];
  const connections = [];
  const waits = [];
  const orders = {};
  const follower = createOrderFollower({
    open: (onEvent, signal) => new Promise((resolve, reject) => connections.push({ send: onEvent, end: resolve, cut: reject, signal })),
    onUpdate: (text) => shown.push(text),
    onOrder: (order) => { orders[order.id] = order; },
    wait: (milliseconds) => { waits.push(milliseconds); return Promise.resolve(); },
  });
  return { follower, shown, connections, waits, orders, last: () => connections.at(-1) };
}

test("shows every status once and stops when the server is done", async () => {
  const t = setup();
  t.follower.start();
  t.last().send(update("A", "PLACED"));
  t.last().send(update("A", "ACCEPTED"));
  t.last().send({ type: "done" });
  t.last().end();
  await settle();
  assert.deepEqual(t.shown, ["A PLACED", "A ACCEPTED"]);
  assert.equal(t.connections.length, 1);
});

test("connects again after a lost connection, without repeating old news", async () => {
  const t = setup();
  t.follower.start();
  t.last().send(update("A", "ACCEPTED"));
  t.last().cut(new Error("network"));
  await settle();
  assert.equal(t.connections.length, 2);
  assert.ok(t.waits[0] >= 5000);
  t.last().send(update("A", "ACCEPTED"));
  t.last().send(update("A", "PREPARING"));
  assert.deepEqual(t.shown, ["A ACCEPTED", "A PREPARING"]);
});

test("a server restart ends the stream without done, so it connects again", async () => {
  const t = setup();
  t.follower.start();
  t.last().end();
  await settle();
  assert.equal(t.connections.length, 2);
});

test("a new order starts a new connection and closes the old one", async () => {
  const t = setup();
  t.follower.start();
  const old = t.last();
  t.follower.start();
  assert.equal(old.signal.aborted, true);
  old.send(update("A", "PLACED"));
  old.cut(new Error("aborted"));
  await settle();
  assert.equal(t.connections.length, 2);
  assert.deepEqual(t.shown, []);
});

test("stop closes the connection for good, and so does an expired login", async () => {
  const t = setup();
  t.follower.start();
  t.follower.stop();
  t.last().cut(new Error("aborted"));
  await settle();
  assert.equal(t.connections.length, 1);
  t.follower.start();
  t.last().cut(Object.assign(new Error("log in again"), { status: 401 }));
  await settle();
  assert.equal(t.connections.length, 2);
});

test("the map moves with the rider and goes away when the order is cancelled", () => {
  const t = setup();
  const map = { restaurant: { lat: 1, lng: 1 }, home: { lat: 2, lng: 2 }, rider: { lat: 1, lng: 1 } };
  t.follower.start();
  t.last().send({ ...update("A", "OUT_FOR_DELIVERY"), map });
  assert.deepEqual(t.orders.A, { id: "A", status: "OUT_FOR_DELIVERY", total: 100, map });
  t.last().send({ type: "rider", id: "A", rider: { lat: 1.5, lng: 1.5 } });
  assert.deepEqual(t.orders.A.map, { ...map, rider: { lat: 1.5, lng: 1.5 } });
  assert.equal(t.orders.A.total, 100); // the rest of the order stays
  assert.equal(t.shown.length, 1); // a moving rider is no news for the chat
  t.last().send({ ...update("A", "CANCELLED"), map: null });
  assert.equal(t.orders.A.map, null);
});

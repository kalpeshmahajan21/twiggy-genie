import assert from "node:assert/strict";
import { test } from "node:test";
import { distanceText, findPlace } from "../app/location.js";

const browser = (answer) => ({ getCurrentPosition: (found, failed) => answer(found, failed) });

test("the place is rounded to about 100 metres before it leaves the browser", async () => {
  const place = await findPlace(browser((found) => found({ coords: { latitude: 12.971123, longitude: 77.604491 } })));
  assert.deepEqual(place, { lat: 12.971, lng: 77.604 });
});

test("a refused, missing or slow location says that the app still works", async () => {
  await assert.rejects(findPlace(undefined), /city in your profile/);
  for (const code of [1, 2, 3]) {
    await assert.rejects(findPlace(browser((_, failed) => failed({ code }))), /city in your profile/);
  }
});

test("shows the distance only if there is one", () => {
  assert.equal(distanceText({ distance_km: 2.3 }), ", 2.3 km away");
  assert.equal(distanceText({ distance_km: 0 }), ", 0 km away");
  assert.equal(distanceText({ distance_km: null }), "");
});

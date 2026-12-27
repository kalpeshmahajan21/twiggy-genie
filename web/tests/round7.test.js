import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { test } from "node:test";
import * as photos from "../app/photos.js";

const read = (file) => readFileSync(new URL(`../app/${file}`, import.meta.url), "utf8");

// ---------- Part A: photos ----------

// Runs photo.js with a tiny React, so the test decides when a picture is there and when the effects run.
function photoOnPage(dish) {
  const { transformSync } = createRequire(import.meta.url)("next/dist/build/swc");
  const { code } = transformSync(read("photo.js"), { jsc: { parser: { syntax: "ecmascript", jsx: true }, transform: { react: { runtime: "automatic" } } }, module: { type: "commonjs" } });
  const values = [];
  let effects = [];
  let next = 0;
  const react = {
    useState(first) { const i = next++; if (!(i in values)) values[i] = first; return [values[i], (value) => { values[i] = value; }]; },
    useEffect(run, needs) { const i = next++; if (!values[i] || needs.some((one, k) => one !== values[i][k])) effects.push(run); values[i] = needs; },
  };
  const element = (type, props, key) => ({ type, props, key });
  const file = { exports: {} };
  const load = (name) => ({ react, "react/jsx-runtime": { jsx: element, jsxs: element }, "./photos": photos })[name];
  new Function("require", "module", "exports", code)(load, file, file.exports);
  const outer = file.exports.default({ dish });
  const draw = () => { next = 0; return typeof outer.type === "function" ? outer.type(outer.props) : (next = 0, file.exports.default({ dish })); };
  let drawn = draw();
  return {
    key: outer.key,
    pictureLoads() { drawn.props.children.props.onLoad(); },
    effectsRun() { effects.splice(0).forEach((run) => run()); drawn = draw(); },
    get look() { return drawn.props.className; },
  };
}

test("a photo that the browser already has is shown, also when it is there before the first effect", () => {
  for (const time of ["first", "second"]) {
    const photo = photoOnPage("Lemon Rice");
    photo.pictureLoads();
    photo.effectsRun();
    assert.equal(photo.look, "photo ready", time);
  }
});

test("another dish in the same place is a new photo", () => {
  assert.equal(photoOnPage("Lemon Rice").key, "Lemon Rice");
});

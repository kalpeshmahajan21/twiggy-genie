// Draws one of our components as HTML, for a test. The files are read the way Next.js reads them.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { transformSync } = require("next/dist/build/swc");
const APP = fileURLToPath(new URL("../app/", import.meta.url));
const loaded = {};

export function load(file) {
  if (loaded[file]) return loaded[file].exports;
  const made = (loaded[file] = { exports: {} });
  const { code } = transformSync(readFileSync(path.join(APP, file), "utf8"), {
    jsc: { parser: { syntax: "ecmascript", jsx: true }, target: "es2022", transform: { react: { runtime: "automatic" } } }, module: { type: "commonjs" },
  });
  const find = (name) => (name.startsWith("./") ? load(name.endsWith(".js") ? name : `${name}.js`) : require(name));
  new Function("require", "module", "exports", code)(find, made, made.exports);
  return made.exports;
}

export function draw(file, props) {
  const { createElement } = require("react");
  return require("react-dom/server").renderToStaticMarkup(createElement(load(file).default, props));
}

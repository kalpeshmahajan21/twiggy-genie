// What a messenger shows when somebody shares the link of the website.
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { test } from "node:test";

const app = new URL("../app/", import.meta.url);

test("a shared link has a title, a text and a picture", () => {
  const layout = readFileSync(new URL("layout.js", app), "utf8");
  assert.match(layout, /metadataBase: new URL\("https:\/\/cravegenie\.vercel\.app"\)/); // else the address of the picture is not complete
  assert.match(layout, /openGraph: \{[^}]*title[^}]*description/);
  assert.ok(existsSync(new URL("opengraph-image.png", app))); // Next.js finds this name by itself
});

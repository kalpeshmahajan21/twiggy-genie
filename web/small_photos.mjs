// Makes the small photos (160 pixels) from the big ones: node small_photos.mjs
import { mkdirSync, readdirSync } from "node:fs";
import { fileURLToPath } from "node:url";
import sharp from "sharp";

const folder = new URL("./public/food/", import.meta.url);
mkdirSync(new URL("small/", folder), { recursive: true });
for (const file of readdirSync(folder).filter((name) => name.endsWith(".webp"))) {
  await sharp(fileURLToPath(new URL(file, folder))).resize(160, 160, { fit: "cover" }).webp({ quality: 72 }).toFile(fileURLToPath(new URL(`small/${file}`, folder)));
}

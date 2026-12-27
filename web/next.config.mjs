/** @type {import("next").NextConfig} */
const config = {
  // A photo never changes under the same address, because the address has a version (app/photos.js).
  headers: async () => [{ source: "/food/:path*", headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }] }],
};

export default config;

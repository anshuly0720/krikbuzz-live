import type { NextConfig } from "next";

// Static export: `next build` writes plain HTML/JS/CSS to out/, which Caddy serves
// from the same origin as the API. No Node server runs in production.
const nextConfig: NextConfig = {
  output: "export",
  trailingSlash: true, // /match/demo/ -> out/match/demo/index.html
  images: { unoptimized: true }, // image optimisation needs a server, so it's off
  // Tailwind CSS v4 runs as a Turbopack loader on every .css file
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
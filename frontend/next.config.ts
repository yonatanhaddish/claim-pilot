import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  // "/" is the public landing page (src/app/page.tsx); the app lives under /claims.
  partialPrefetching: true,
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

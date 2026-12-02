import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  // "/" is the public landing page (src/app/page.tsx); the app lives under /claims.
  partialPrefetching: true,
  // The dev-only "N" badge sits bottom-left by default, on top of the sidebar footer.
  devIndicators: { position: "bottom-right" },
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

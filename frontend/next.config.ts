import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  cacheComponents: true,
  // "/" has no page: the claim queue is the home screen. Done here (before
  // rendering) rather than with redirect() in a page, which Next 16 flags
  // during prerender validation.
  async redirects() {
    return [{ source: "/", destination: "/claims", permanent: false }];
  },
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

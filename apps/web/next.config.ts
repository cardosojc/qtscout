import path from "node:path";
import type { NextConfig } from "next";

// The browser only ever calls the same-origin `/api/*`, which goes to the API
// here. Fixed at build time: in the image it's the compose service (Dockerfile).
const apiOrigin = (process.env.API_ORIGIN ?? "http://localhost:3001").replace(/\/$/, "");

const nextConfig: NextConfig = {
  // The server and only what it needs, for the container. The workspace's root
  // is two folders up.
  output: "standalone",
  outputFileTracingRoot: path.join(__dirname, "../.."),
  // Workspace packages ship raw TypeScript; Next must transpile them.
  transpilePackages: ["@qtscout/types"],
  experimental: {
    // The AI rewrite and the SIIE imports can take longer than the default 30 s.
    proxyTimeout: 120_000,
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${apiOrigin}/api/:path*` }];
  },
};

export default nextConfig;

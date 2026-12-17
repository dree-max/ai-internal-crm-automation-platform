import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  devIndicators: false,
  // Allows the E2E harness to build into an isolated folder (.next-e2e)
  // so it never touches the running production build in .next.
  distDir: process.env.NEXT_DIST_DIR || ".next",
};

export default nextConfig;

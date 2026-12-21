import type { NextConfig } from "next";

/**
 * Where the Next server should forward `/api/*` requests. Keeping the browser
 * on the same origin as the UI avoids CORS entirely and means the API host is
 * never exposed to the client. Override with API_PROXY_TARGET when the API is
 * not reachable at the local default.
 */
const API_TARGET = (
  process.env.API_PROXY_TARGET ||
  process.env.NEXT_PUBLIC_API_URL ||
  "http://localhost:8000"
).replace(/\/$/, "");

const isDev = process.env.NODE_ENV !== "production";

/**
 * Clickjacking protection: by default nobody may frame the app. A hosted preview
 * (or a partner embedding the CRM in a portal) can opt in explicitly, e.g.
 *   FRAME_ANCESTORS="'self' https://*.example.com"
 * X-Frame-Options cannot express a list, so it is dropped whenever framing is
 * allowed - frame-ancestors in the CSP is the modern, sufficient control.
 */
const frameAncestors = (process.env.FRAME_ANCESTORS || "'none'").trim();
const allowFraming = frameAncestors !== "'none'";

function apiOrigin(): string {
  try {
    return new URL(API_TARGET).origin;
  } catch {
    return "";
  }
}

const connectSources = ["'self'", apiOrigin(), isDev ? "ws: wss:" : ""]
  .filter(Boolean)
  .join(" ");

const contentSecurityPolicy = [
  "default-src 'self'",
  // Next injects inline bootstrap scripts; eval is only needed by dev tooling.
  `script-src 'self' 'unsafe-inline'${isDev ? " 'unsafe-eval'" : ""}`,
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data: blob:",
  "font-src 'self' data:",
  `connect-src ${connectSources}`,
  "media-src 'self'",
  "worker-src 'self' blob:",
  "manifest-src 'self'",
  "object-src 'none'",
  "frame-src 'none'",
  `frame-ancestors ${frameAncestors}`,
  "base-uri 'self'",
  "form-action 'self'",
].join("; ");

const securityHeaders = [
  { key: "Content-Security-Policy", value: contentSecurityPolicy },
  { key: "X-Content-Type-Options", value: "nosniff" },
  ...(allowFraming ? [] : [{ key: "X-Frame-Options", value: "DENY" }]),
  // Never leak the CRM URL (which may contain a lead id) to third parties.
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(), payment=()" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  { key: "X-DNS-Prefetch-Control", value: "off" },
  ...(isDev
    ? []
    : [{ key: "Strict-Transport-Security", value: "max-age=31536000; includeSubDomains" }]),
];

/**
 * Hostnames allowed to request dev assets (HMR, RSC payloads) during `next dev`.
 * Preview proxies and LAN testing need to be listed explicitly; this has no
 * effect on production builds.
 */
const allowedDevOrigins = (process.env.ALLOWED_DEV_ORIGINS || "127.0.0.1,localhost")
  .split(",")
  .map((origin) => origin.trim())
  .filter(Boolean);

const nextConfig: NextConfig = {
  allowedDevOrigins,
  reactStrictMode: true,
  devIndicators: false,
  // Hides the framework version from response headers.
  poweredByHeader: false,
  // Allows the E2E harness to build into an isolated folder (.next-e2e)
  // so it never touches the running production build in .next.
  distDir: process.env.NEXT_DIST_DIR || ".next",
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${API_TARGET}/api/:path*` },
      { source: "/health", destination: `${API_TARGET}/health` },
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;

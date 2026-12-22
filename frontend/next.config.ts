import type { NextConfig } from "next";

// Caddy sends /api to FastAPI in an installation. During development, set API_URL
// (for example http://127.0.0.1:8000) and Next forwards /api itself.
const apiUrl = process.env.API_URL;

const config: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  rewrites: async () => (apiUrl ? [{ source: "/api/:path*", destination: `${apiUrl}/api/:path*` }] : []),
};

export default config;

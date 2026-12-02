/** @type {import('next').NextConfig} */
const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://127.0.0.1:8000";

const nextConfig = {
  // Proxy browser API calls to FastAPI so the app works from any device
  // that can reach the frontend (no CORS, no hard-coded localhost).
  async rewrites() {
    return [{ source: "/backend/:path*", destination: `${BACKEND}/:path*` }];
  },
};

export default nextConfig;

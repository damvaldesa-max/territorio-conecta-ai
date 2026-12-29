import type { NextConfig } from "next";

const backend = process.env.BACKEND_URL || "http://localhost:8000";

const config: NextConfig = {
  output: "standalone",
  // react-leaflet no tolera el doble montaje de StrictMode en desarrollo («Map container is being reused»).
  reactStrictMode: false,
  // Las búsquedas territoriales pueden tardar (Overpass): ampliar el tiempo de espera del proxy.
  experimental: { proxyTimeout: 180_000 },
  // El navegador solo habla con el frontend; las llamadas /api se reenvían al backend (sin exponer claves).
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backend}/api/:path*` }];
  },
};

export default config;

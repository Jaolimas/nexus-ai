import path from "node:path";
import type { NextConfig } from "next";

const apiBaseUrl = process.env.API_BASE_URL ?? "http://127.0.0.1:8000";

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "no-referrer" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
];

const config: NextConfig = {
  poweredByHeader: false,
  // Servidor com só o necessário, para a imagem de produção.
  output: "standalone",
  outputFileTracingRoot: path.join(__dirname, "../.."),
  // No aplicativo, o botão de desenvolvimento do Next só confundiria.
  devIndicators: process.env.NEXUS_DESKTOP ? false : { position: "bottom-right" },
  turbopack: { root: path.join(__dirname, "../..") },
  // O navegador só fala com esta origem; a API não precisa de CORS.
  rewrites: async () => [{ source: "/api/:path*", destination: `${apiBaseUrl}/api/:path*` }],
  headers: async () => [{ source: "/:path*", headers: securityHeaders }],
};

export default config;

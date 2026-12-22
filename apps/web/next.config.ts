import type { NextConfig } from "next";
import path from "node:path";

const port = Number(process.env.KIT_API_PORT ?? "3261");
if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error("Invalid API port");

const config: NextConfig = {
  output: "standalone",
  outputFileTracingRoot: path.resolve(__dirname, "../.."),
  logging: { incomingRequests: { ignore: [/\/auth\/return/] } },
  devIndicators: false,
  poweredByHeader: false,
  transpilePackages: ["@zeroone-delivery/ui", "@zeroone-delivery/api-client"],
  async rewrites() {
    if (process.env.NODE_ENV === "production") return [];
    return [{ source: "/api/:path*", destination: `http://127.0.0.1:${port}/api/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Content-Type-Options", value: "nosniff" },
          {
            key: "Content-Security-Policy",
            value: "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'",
          },
        ],
      },
    ];
  },
};
export default config;

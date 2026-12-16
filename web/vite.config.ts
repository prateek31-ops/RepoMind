import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";

const target = process.env.API_TARGET ?? "http://127.0.0.1:8000";
export default defineConfig({
  plugins: [react(), tailwind()],
  server: {
    headers: {
      "X-Frame-Options": "DENY",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "strict-origin-when-cross-origin",
      "Content-Security-Policy":
        "frame-ancestors 'none'; base-uri 'self'; object-src 'none'; form-action 'self'",
    },
    proxy: {
      "^/api/v1/repositories/[^/]+/snapshots/[^/]+/analysis/(github|review)$": {
        target,
        timeout: 65000,
      },
      ...Object.fromEntries(
        ["/api/", "/health/", "/docs", "/openapi.json"].map((path) => [
          path,
          { target, timeout: 9000 },
        ]),
      ),
    },
  },
  test: { include: ["src/**/*.test.ts"], maxWorkers: 1 },
});

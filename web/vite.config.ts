import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";
import tailwind from "@tailwindcss/vite";

const target = process.env.API_TARGET ?? "http://127.0.0.1:8000";
export default defineConfig({
  plugins: [react(), tailwind()],
  server: {
    proxy: Object.fromEntries(
      ["/api/", "/health/", "/docs", "/openapi.json"].map((path) => [
        path,
        { target, timeout: 9000 },
      ]),
    ),
  },
  test: { include: ["src/**/*.test.ts"], maxWorkers: 1 },
});

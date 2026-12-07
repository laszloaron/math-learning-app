/// <reference types="vitest/config" />
import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// docs/frontend.md §11: the dev server proxies /api and /media to the backend
// (the SSE stream goes through the same proxy). docs/architecture.md §9.
const backend = "http://localhost:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
  },
  server: {
    proxy: {
      "/api": { target: backend },
      "/media": { target: backend },
    },
  },
  test: {
    environment: "jsdom",
    // The origin the API client uses in tests; the MSW handlers (src/test/server.ts) mock it.
    environmentOptions: { jsdom: { url: "http://localhost:3000" } },
    setupFiles: ["./src/test/setup.ts"],
    globals: true,
    css: false,
  },
});

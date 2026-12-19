import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";
import { defineConfig } from "vitest/config";

// The one .env lives at the repo root (shared with the backend), so read it from "..".
// Ports come from it; nothing here is machine-specific.
export default defineConfig(({ mode }) => {
  const env = { ...loadEnv(mode, "..", ""), ...process.env };
  const frontendPort = Number(env.FRONTEND_PORT || 5173);
  const backendPort = Number(env.BACKEND_PORT || 8000);
  // HOST from .env, like the backend. Default 0.0.0.0: the app runs on another machine
  // on the LAN and is opened from elsewhere. 127.0.0.1 keeps it on this computer only.
  const server = {
    host: env.HOST || "0.0.0.0",
    port: frontendPort,
    strictPort: true,
    // Same-origin /api calls in the browser; Vite forwards them to FastAPI.
    proxy: { "/api": `http://127.0.0.1:${backendPort}` },
  };

  return {
    envDir: "..",
    plugins: [react()],
    server,
    preview: server,
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
    },
  };
});

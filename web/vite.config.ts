import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev proxy target for /api and /assets. Defaults to the local backend on :8000;
// override with PRISM_API_TARGET when the backend runs elsewhere (e.g. another port).
const apiTarget = process.env.PRISM_API_TARGET || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: apiTarget, changeOrigin: true },
      "/assets": { target: apiTarget, changeOrigin: true },
    },
  },
});

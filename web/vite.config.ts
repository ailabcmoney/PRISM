import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev proxy target. Defaults to the local backend on :8000; override with PRISM_API_TARGET
// when the backend runs elsewhere (e.g. another port, or the deployed CloudFront domain).
// Besides /api, the media endpoints 307-redirect to same-origin blob paths that are served
// straight from S3 (via CloudFront in prod): rendered clips → /renders/*, source videos →
// /sessions/*, streamer avatars → /avatars/*, session/clip posters → /posters/*. Every one
// of those prefixes must be proxied too, or the <img>/<video> follows the redirect to the
// SPA fallback (index.html) and fails to load. /assets covers backend static media.
const apiTarget = process.env.PRISM_API_TARGET || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: apiTarget, changeOrigin: true },
      "/assets": { target: apiTarget, changeOrigin: true },
      "/renders": { target: apiTarget, changeOrigin: true },
      "/sessions": { target: apiTarget, changeOrigin: true },
      "/avatars": { target: apiTarget, changeOrigin: true },
      "/posters": { target: apiTarget, changeOrigin: true },
    },
  },
});

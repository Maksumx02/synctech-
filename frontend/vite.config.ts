import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Proxy /api ke FastAPI lokal saat development.
// Di produksi (Mini Gateway), Caddy melayani /api/* dan SPA fallback dari dist/.
export default defineConfig({
  plugins: [react()],
  server: {
    host: true,
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});

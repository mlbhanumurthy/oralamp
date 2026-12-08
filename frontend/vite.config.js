import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// During development the API is proxied, so the browser talks to one origin and
// the Flask session cookie works without cross-site settings.
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": { target: "http://127.0.0.1:5000", changeOrigin: false },
    },
  },
  build: { outDir: "dist" },
});

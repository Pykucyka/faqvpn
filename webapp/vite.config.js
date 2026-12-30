import { defineConfig } from "vite";
import preact from "@preact/preset-vite";

export default defineConfig({
  plugins: [preact()],
  build: { target: "es2020", chunkSizeWarningLimit: 400 },
  server: { proxy: { "/api": "http://127.0.0.1:8130", "/media": "http://127.0.0.1:8130" } },
});

import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

const API = process.env.BUILDSIGNAL_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, proxy: { "/api": API, "/docs": API, "/openapi.json": API } },
  preview: { port: 4173, proxy: { "/api": API } },
  build: { chunkSizeWarningLimit: 1200 },
});

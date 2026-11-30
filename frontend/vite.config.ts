import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    // En desarrollo el backend FastAPI corre en :8000 (make dev)
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
});

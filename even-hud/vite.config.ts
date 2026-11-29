import { defineConfig } from "vite";

export default defineConfig({
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api/v2": {
        target: "http://127.0.0.1:8090",
        changeOrigin: true,
      },
      "/ws/hud": {
        target: "ws://127.0.0.1:8090",
        ws: true,
      },
    },
  },
});

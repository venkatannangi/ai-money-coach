import react from "@vitejs/plugin-react";
import { defineConfig, type ProxyOptions } from "vite";

const api: ProxyOptions = {
  target: "http://127.0.0.1:8000",
  configure: (proxy) => {
    // If the backend stops, drop the browser's connection too. Otherwise live events look open for ever.
    proxy.on("proxyRes", (fromBackend, _request, toBrowser) => {
      fromBackend.on("close", () => {
        if (!fromBackend.complete) toBrowser.destroy();
      });
    });
  },
};

export default defineConfig({
  plugins: [react()],
  // The backend only accepts this port, so fail rather than pick another.
  server: { port: 5173, strictPort: true, proxy: { "/api": api } },
});

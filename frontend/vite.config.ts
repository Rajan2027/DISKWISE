import { defineConfig } from "vitest/config";
import { loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  // Where the dev server forwards /api requests. Override without editing this file, e.g. in PowerShell:
  //   $env:DISKWISE_API_URL = "http://127.0.0.1:8001"
  // The default uses 127.0.0.1 rather than "localhost", which can resolve to IPv6 and reach a different program.
  const env = loadEnv(mode, ".", "DISKWISE_");
  const api = env.DISKWISE_API_URL || "http://127.0.0.1:8000";
  return {
    plugins: [react()],
    build: {
      // Plotly (about 4.8 MB, loaded on demand by components/Plot.tsx) is the only chunk above Vite's default 500 kB warning,
      // and it cannot be split further: the 3-D UMAP needs the full distribution. The limit is raised to just above its size.
      // NOTE: this also silences the warning for the app's own bundle (about 500 kB today), so when adding large dependencies,
      // read the chunk sizes printed by `npm run build` instead of relying on the warning.
      chunkSizeWarningLimit: 5000,
      rollupOptions: { output: { manualChunks: { plotly: ["plotly.js-dist-min"] } } },
    },
    server: { port: 5173, proxy: { "/api": api } },
    test: { environment: "jsdom", setupFiles: ["./src/test/setup.ts"], css: false },
  };
});

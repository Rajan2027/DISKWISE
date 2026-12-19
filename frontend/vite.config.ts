import { defineConfig } from "vitest/config";
import { loadEnv } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig(({ mode }) => {
  // Where the dev server forwards /api requests.
  // Override using DISKWISE_API_URL without editing this file.
  const env = loadEnv(mode, ".", "DISKWISE_");
  const api = env.DISKWISE_API_URL || "http://127.0.0.1:8000";

  return {
    plugins: [react()],

    build: {
      // Plotly is loaded on demand by components/Plot.tsx.
      chunkSizeWarningLimit: 5000,

      // Vite 8 / Rolldown-compatible manual code splitting.
      rolldownOptions: {
        output: {
          codeSplitting: {
            groups: [
              {
                name: "plotly",
                test: /plotly\.js-dist-min/,
              },
            ],
          },
        },
      },
    },

    // Preserve backend API proxy.
    server: {
      port: 5173,
      proxy: {
        "/api": api,
      },
    },

    // Preserve Vitest configuration.
    test: {
      environment: "jsdom",
      setupFiles: ["./src/test/setup.ts"],
      css: false,
    },
  };
});

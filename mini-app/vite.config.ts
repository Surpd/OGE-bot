import { defineConfig } from "vitest/config";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
export default defineConfig(({ mode }) => ({
  resolve: {
    alias: {
      "@next/gravity-segmented": fileURLToPath(
        new URL(
          "./node_modules/@gravity-ui/uikit/build/esm/components/SegmentedRadioGroup/index.js",
          import.meta.url,
        ),
      ),
    },
  },
  base: "./",
  plugins: [react()],
  build: {
    outDir: mode === "pilot" ? "dist-pilot" : "dist",
    license: { fileName: "licenses/bundled.md" },
    rollupOptions: {
      input: mode === "pilot" ? "next.html" : {
        app: "index.html",
        concepts: "concepts.html",
        next: "next.html",
      },
    },
  },
  test: { include: ["tests/**/*.unit.ts"] },
}));

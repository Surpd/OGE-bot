import { defineConfig } from "vitest/config";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { loadEnv } from "vite";

function pilotOrigin(value: string | undefined) {
  const url = value && URL.canParse(value) ? new URL(value) : undefined;
  if (!url || url.protocol !== "https:" || (value !== url.origin && value !== url.origin + "/")) {
    throw new Error("VITE_PILOT_API_ORIGIN must be an HTTPS origin without a path.");
  }
  return url.origin;
}

export default defineConfig(({ mode }) => {
  const pilot = mode === "pilot";
  const apiOrigin = pilot
    ? pilotOrigin(loadEnv(mode, process.cwd(), "VITE_").VITE_PILOT_API_ORIGIN)
    : "";
  return {
    define: { "import.meta.env.VITE_PILOT_API_ORIGIN": JSON.stringify(apiOrigin) },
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
      copyPublicDir: !pilot,
      outDir: pilot ? "dist-pilot" : "dist",
      license: { fileName: "licenses/bundled.md" },
      rollupOptions: {
        input: pilot ? "next.html" : {
          app: "index.html",
          concepts: "concepts.html",
          next: "next.html",
        },
      },
    },
    test: { include: ["tests/**/*.unit.ts"] },
  };
});

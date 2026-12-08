import { defineConfig } from "@playwright/test";
import next from "./playwright.next.config";

const origin = "http://127.0.0.1:4189";
const apiOrigin = "https://pilot-api.example.test";
export default defineConfig({
  ...next,
  testMatch: "pilot-split.spec.ts",
  use: { ...next.use, baseURL: origin },
  webServer: {
    command: "npm run build:pilot && npm run preview -- --mode pilot --port 4189 --strictPort",
    env: { VITE_PILOT_API_ORIGIN: apiOrigin },
    url: origin,
    timeout: 120_000,
  },
});

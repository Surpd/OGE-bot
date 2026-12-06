import { defineConfig } from "@playwright/test";
const port = 4187;
export default defineConfig({
  testDir: "./tests",
  testMatch: /next-.*\.spec\.ts$/,
  workers: 2,
  timeout: 60000,
  use: {
    baseURL: process.env.MINI_APP_TEST_URL ?? "http://127.0.0.1:" + port,
    viewport: { width: 390, height: 844 },
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: {
        browserName: "chromium",
        launchOptions: {
          executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH,
        },
      },
    },
    {
      name: "webkit",
      use: {
        browserName: "webkit",
        launchOptions: {
          executablePath: process.env.PLAYWRIGHT_WEBKIT_EXECUTABLE_PATH,
        },
      },
    },
  ],
  webServer: process.env.MINI_APP_TEST_URL
    ? undefined
    : {
        command: "npm run preview -- --port " + port + " --strictPort",
        url: "http://127.0.0.1:" + port + "/next.html",
        reuseExistingServer: !process.env.CI,
        timeout: 60000,
      },
});

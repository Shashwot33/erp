import { defineConfig, devices } from "@playwright/test";

const chromium = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  use: {
    ...devices["Desktop Chrome"],
    baseURL: "http://localhost:5174",
    serviceWorkers: "block",
    launchOptions: chromium ? { executablePath: chromium } : undefined,
  },
  webServer: {
    command: "npm run build -w @sansar/portal && npm run preview -w @sansar/portal",
    url: "http://localhost:5174",
    reuseExistingServer: !process.env.CI,
    timeout: 60000,
  },
});

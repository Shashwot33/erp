import { defineConfig, devices } from "@playwright/test";

const chromium = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH;

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  use: {
    ...devices["Desktop Chrome"],
    baseURL: "http://localhost:5194",
    serviceWorkers: "block",
    launchOptions: chromium ? { executablePath: chromium } : undefined,
  },
  webServer: [
    {
      command: "npm run build -w @sansar/portal && npm run preview -w @sansar/portal -- --port 5194 --strictPort",
      url: "http://localhost:5194",
      env: { VITE_DEMO_ROLE_SWITCHER: "true", VITE_DEMO_ADMIN_URL: "http://localhost:5193" },
      reuseExistingServer: false,
      timeout: 60000,
    },
    {
      command: "npm run dev -w @sansar/admin -- --port 5193",
      url: "http://localhost:5193",
      env: { VITE_DEMO_ROLE_SWITCHER: "true", VITE_DEMO_PORTAL_URL: "http://localhost:5194" },
      reuseExistingServer: false,
      timeout: 60000,
    },
  ],
});

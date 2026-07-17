import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  timeout: 60_000,
  retries: 0,
  workers: 1,
  use: {
    baseURL: "http://localhost:3000",
    // iPhone 14 metrics, but rendered by chromium (webkit is not installed in CI)
    ...devices["iPhone 14"],
    browserName: "chromium",
    launchOptions: {
      // sandboxed CI containers run as root without /dev/shm; software WebGL for MapLibre
      args: ["--no-sandbox", "--disable-dev-shm-usage", "--enable-unsafe-swiftshader"],
    },
  },
  webServer: {
    command: "npm run dev",
    url: "http://localhost:3000/login",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});

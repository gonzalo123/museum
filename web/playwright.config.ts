import { defineConfig, devices } from "@playwright/test";

const previewBase = process.env.NESTED_BASE === "1" ? " --base /museum/" : "";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: "list",
  use: {
    baseURL: "http://127.0.0.1:4173",
    trace: "retain-on-failure",
  },
  projects: [
    { name: "desktop", use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } } },
    { name: "touch", use: { ...devices["Pixel 7"], viewport: { width: 360, height: 640 } } },
  ],
  webServer: {
    command: `npm run preview -- --host 127.0.0.1 --port 4173${previewBase}`,
    port: 4173,
    reuseExistingServer: false,
  },
});

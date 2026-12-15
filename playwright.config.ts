import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./tests/browser",
  fullyParallel: true,
  retries: 0,
  use: {
    baseURL: "http://127.0.0.1:4175/navigation-replay/",
    trace: "retain-on-failure",
  },
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 4175 --strictPort",
    url: "http://127.0.0.1:4175/navigation-replay/",
    reuseExistingServer: !process.env.CI,
  },
});

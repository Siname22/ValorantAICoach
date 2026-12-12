import { defineConfig, devices } from '@playwright/test';

const channel = process.env['PLAYWRIGHT_CHANNEL'] || 'chrome';

export default defineConfig({
  testDir: './tests',
  testMatch: /demo-02\.spec\.ts/,
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:4205',
    channel,
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: 'Desktop Chrome',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1366, height: 768 },
      },
    },
  ],
  webServer: {
    command: 'node scripts/serve-demo-02.mjs',
    url: 'http://127.0.0.1:4205/',
    reuseExistingServer: false,
    timeout: 60 * 1000,
  },
});

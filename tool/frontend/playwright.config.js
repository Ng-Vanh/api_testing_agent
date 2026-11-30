import { defineConfig } from '@playwright/test';
export default defineConfig({
  testDir: './tests', timeout: 30000, workers: 1, retries: 0,
  use: { baseURL: process.env.APITEST_E2E_URL || 'http://127.0.0.1:5173',
    headless: true, viewport: { width: 1280, height: 900 },
    launchOptions: { executablePath: process.env.CHROME_BIN || undefined },
    trace: 'retain-on-failure', screenshot: 'only-on-failure' },
});

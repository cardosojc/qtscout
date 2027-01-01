import { defineConfig, devices } from '@playwright/test'
import { TEST_USER } from './e2e/helpers/auth'

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 2 : 0,
  workers: 1,
  // The CI runner is slow: it shares a small server with other apps.
  timeout: process.env.CI ? 90_000 : 30_000,
  expect: { timeout: process.env.CI ? 20_000 : 5_000 },
  reporter: 'html',

  use: {
    baseURL: 'http://localhost:3000',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    video: 'retain-on-failure',
  },

  projects: [
    {
      name: 'setup',
      testMatch: /global\.setup\.ts/,
    },
    {
      name: 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        storageState: '.auth/user.json',
      },
      dependencies: ['setup'],
    },
  ],

  // Start both the web app (:3000) and the API (:3001, uvicorn). The web proxies
  // /api/* to API_ORIGIN; the API runs on a throwaway SQLite database
  // (apps/api/e2e.db), recreated and seeded with the e2e user on every run.
  webServer: [
    {
      command: 'npm run dev',
      env: { API_ORIGIN: process.env.API_ORIGIN ?? 'http://localhost:3001' },
      url: 'http://localhost:3000',
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
    {
      command: `uv run python scripts/local_db.py e2e.db --seed ${TEST_USER.email} --password '${TEST_USER.password}' --name '${TEST_USER.name}' --username ${TEST_USER.username} && uv run uvicorn app.main:app --app-dir src --port 3001`,
      cwd: 'apps/api',
      env: { DATABASE_URL: 'sqlite:///./e2e.db' },
      url: 'http://localhost:3001/api/health',
      reuseExistingServer: !process.env.CI,
      timeout: 180_000,
    },
  ],
})

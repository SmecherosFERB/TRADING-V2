import { defineConfig } from '@playwright/test'

// Crypto Pro page tests: the real app (backend + built frontend) with fake market data. `npm run e2e`
export default defineConfig({
  testDir: '.',
  testMatch: '*.e2e.ts',
  timeout: 60_000,
  workers: 1,
  reporter: 'list',
  use: { baseURL: 'http://127.0.0.1:8013', trace: 'off' },
  webServer: {
    // a fresh, empty data folder every run; no scheduler, so no real downloads
    command: 'rm -rf ../.e2e-data && TV2_DATA_DIR=../.e2e-data TV2_SCHEDULER=0 uv run uvicorn app.api:create_app --factory --port 8013',
    cwd: '../../backend',
    url: 'http://127.0.0.1:8013/api/health',
    reuseExistingServer: false,
    timeout: 120_000,
  },
})

import { defineConfig } from '@playwright/test'

const externalDashboard = process.env.AGENTLOADLAB_TEST_URL

export default defineConfig({
  testDir: './browser',
  workers: 1,
  timeout: 55_000,
  use: {
    baseURL: externalDashboard ?? 'http://127.0.0.1:8789',
    channel: process.env.AGENTLOADLAB_BROWSER === 'default' ? undefined : process.env.AGENTLOADLAB_BROWSER || 'chrome',
    viewport: { width: 1440, height: 900 },
  },
  webServer: externalDashboard ? undefined : {
    command: 'cd .. && uv run --offline agentloadlab dashboard --port 8789 --no-browser',
    url: 'http://127.0.0.1:8789',
    timeout: 30_000,
  },
})

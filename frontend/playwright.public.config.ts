import { defineConfig } from '@playwright/test'

const baseURL = 'http://127.0.0.1:4180/AgentLoadLab/'
const browser = process.env.AGENTLOADLAB_BROWSER || 'chrome'
export default defineConfig({
  testDir: './public-tests',
  workers: 1,
  use: {
    baseURL,
    channel: browser === 'default' ? undefined : browser,
    viewport: { width: 1440, height: 900 },
  },
  webServer: {
    command: 'npm run preview:public -- --host 127.0.0.1 --port 4180 --strictPort',
    url: baseURL,
  },
})

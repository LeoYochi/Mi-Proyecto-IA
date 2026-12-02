import { defineConfig } from '@playwright/test'
export default defineConfig({ testDir: './tests', use: { baseURL: 'http://localhost:5173', ...(process.env.PLAYWRIGHT_CHROME ? { channel: 'chrome' } : {}) }, webServer: { command: 'npm run dev', url: 'http://127.0.0.1:5173', reuseExistingServer: true } })

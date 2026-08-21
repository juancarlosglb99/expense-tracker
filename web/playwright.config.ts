import { defineConfig } from '@playwright/test'
import fs from 'node:fs'

// Prefer the pre-installed Chromium when present (CI/sandbox images);
// otherwise fall back to Playwright's own managed browser.
const PREINSTALLED = '/opt/pw-browsers/chromium'
const executablePath =
  process.env.PLAYWRIGHT_CHROMIUM_PATH ??
  (fs.existsSync(PREINSTALLED) ? PREINSTALLED : undefined)

export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 30_000,
  reporter: [['list']],
  use: {
    baseURL: process.env.E2E_BASE_URL ?? 'http://127.0.0.1:5173',
    viewport: { width: 1280, height: 900 },
    launchOptions: executablePath ? { executablePath } : {},
  },
})

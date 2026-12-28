import { defineConfig } from '@playwright/test'
import { fileURLToPath } from 'node:url'

const baseURL = process.env.WORKSPACE_URL ?? 'http://127.0.0.1:8011'
const python = process.platform === 'win32' ? '.\\.venv\\Scripts\\python.exe' : '.venv/bin/python'
export default defineConfig({
  testDir: './tests',
  timeout: 30000,
  use: {
    baseURL,
    viewport: { width: 1440, height: 920 },
    launchOptions: { executablePath: process.env.BROWSER_EXECUTABLE },
    screenshot: 'only-on-failure',
  },
  webServer: process.env.WORKSPACE_URL
    ? undefined
    : {
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        command: python + ' -m uvicorn backend.api:app --host 127.0.0.1 --port 8011',
        url: baseURL + '/api/v1/health',
      },
})

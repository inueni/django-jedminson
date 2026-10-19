import { defineConfig, devices } from '@playwright/test'
import { fileURLToPath } from 'node:url'


export default defineConfig({
    testDir: './tests/browser',
    testMatch: '**/*.spec.js',
    workers: 1,
    outputDir: './build/test-results',
    reporter: [['list'], ['html', {outputFolder: './build/playwright-report', open: 'never'}]],
    use: {
        baseURL: 'http://127.0.0.1:8770',
        trace: 'retain-on-failure',
        screenshot: 'only-on-failure',
    },
    projects: [{name: 'chromium', use: {...devices['Desktop Chrome']}}],
    webServer: {
        command: 'python frontend/tests/browser/serve.py',
        cwd: fileURLToPath(new URL('..', import.meta.url)),
        url: 'http://127.0.0.1:8770/editor/',
        reuseExistingServer: false,
        gracefulShutdown: {signal: 'SIGTERM', timeout: 5000},
    },
})

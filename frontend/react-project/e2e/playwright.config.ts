import { defineConfig, devices } from '@playwright/test';

// Runs inside the mcr.microsoft.com/playwright container on the ams-e2e compose network
// (see compose.yml and ../scripts/check.sh).
export default defineConfig({
    testDir: './tests',
    outputDir: './test-results/playwright',
    globalSetup: './tests/global-setup.ts',
    globalTeardown: './tests/global-teardown.ts',
    fullyParallel: true,
    workers: Number(process.env.E2E_WORKERS || 3),
    retries: 0,
    timeout: 120_000,
    expect: { timeout: 15_000 },
    reporter: [['list'], ['json', { outputFile: './test-results/results.json' }]],
    use: {
        ...devices['Desktop Chrome'],
        baseURL: process.env.BASE_URL || 'http://frontend:3000',
        viewport: { width: 1366, height: 900 },
        locale: 'en-GB',
        timezoneId: 'UTC',
        trace: 'retain-on-failure',
        screenshot: 'only-on-failure',
    },
});

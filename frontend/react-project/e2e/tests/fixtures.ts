import { test as base, expect, Page, TestInfo, APIRequestContext } from '@playwright/test';
import * as fs from 'fs';
import * as path from 'path';
import { findKnownProblem } from './known-problems';
import { ADMIN, FIXED_TIME, Lang, PASSWORD } from './pages';

// The API is on the app's own origin: the Vite dev server forwards /api/ to the backend, as nginx
// does in production. So the browser and these helpers never call the backend directly.
export const APP_URL = process.env.BASE_URL || 'http://frontend:5173';
export const CONSOLE_DIR = path.join(__dirname, '..', 'test-results', 'console');
export const API_RECORD_DIR = path.join(__dirname, '..', 'test-results', 'api');
export const SCREENSHOT_DIR = path.join(__dirname, '..', 'screenshots');

/** The localStorage keys and encoding the app itself uses (store/modules/i18n, services/jwt-token). */
const LANG_KEY = Buffer.from(Buffer.from('i18n').toString('base64')).toString('base64');
const TOKEN_KEY = Buffer.from(Buffer.from('access_token').toString('base64')).toString('base64');
export const encodeLang = (lang: Lang) => Buffer.from(Buffer.from(lang).toString('base64')).toString('base64');

export interface ConsoleProblem {
    pageId: string;
    kind: 'console.error' | 'pageerror';
    message: string;
    known?: string;
}

/** Collects console errors and uncaught exceptions, each attributed to the page being looked at. */
export class ErrorLog {
    problems: ConsoleProblem[] = [];
    pageId = 'unknown';

    constructor(page: Page, private lang: Lang) {
        page.on('console', (msg) => {
            if (msg.type() === 'error') this.add('console.error', msg.text());
        });
        page.on('pageerror', (err) => this.add('pageerror', `${err.name}: ${err.message}`));
    }

    private add(kind: ConsoleProblem['kind'], message: string) {
        const known = findKnownProblem(this.pageId, this.lang, message);
        this.problems.push({ pageId: this.pageId, kind, message: message.slice(0, 2000), known: known?.id });
    }

    unexpected() {
        return this.problems.filter((p) => !p.known);
    }

    /** Saves what was seen for the run summary and fails on anything not in the known problems. */
    check(testInfo: TestInfo) {
        fs.mkdirSync(CONSOLE_DIR, { recursive: true });
        const file = path.join(CONSOLE_DIR, `${testInfo.testId}.json`);
        fs.writeFileSync(file, JSON.stringify({ title: testInfo.titlePath.join(' > '), lang: this.lang, problems: this.problems }, null, 1));
        for (const p of this.problems.filter((p) => p.known)) {
            testInfo.annotations.push({ type: 'known problem', description: `${p.known} on ${p.pageId}` });
        }
        const unexpected = this.unexpected().map((p) => `${p.pageId}: [${p.kind}] ${p.message.split('\n')[0]}`);
        expect(unexpected, 'console errors or exceptions that are not in tests/known-problems.ts').toEqual([]);
    }
}

type LoginData = Record<string, unknown>;
const loginCache = new Map<string, LoginData>();

export async function apiLogin(request: APIRequestContext, username: string) {
    const response = await request.post(`${APP_URL}/api/v1/web-login/`, { data: { username, password: PASSWORD } });
    return response;
}

async function adminLoginData(request: APIRequestContext, lang: Lang): Promise<LoginData> {
    const username = ADMIN[lang].username;
    if (!loginCache.has(username)) {
        const response = await apiLogin(request, username);
        expect(response.status(), `web login of ${username}`).toBe(200);
        loginCache.set(username, await response.json());
    }
    return loginCache.get(username)!;
}

/** Stores language and session the way the app does after its language switch and login. */
export async function presetStorage(page: Page, lang: Lang, login?: LoginData) {
    await page.addInitScript(
        ([langKey, langValue, tokenKey, token]) => {
            // Also runs on about:blank, which has no localStorage. https: for runs against nginx.
            if (!['http:', 'https:'].includes(window.location.protocol)) return;
            window.localStorage.setItem(langKey, langValue);
            if (token) window.localStorage.setItem(tokenKey, token);
        },
        [LANG_KEY, encodeLang(lang), TOKEN_KEY, login ? JSON.stringify(login) : ''],
    );
}

export async function storedLang(page: Page): Promise<string | null> {
    return page.evaluate((key) => {
        const v = window.localStorage.getItem(key);
        return v ? atob(atob(v)) : null;
    }, LANG_KEY);
}

/** Opens a hash path as a fresh document and waits until it has settled. */
export async function openPage(page: Page, hashPath: string) {
    // A different hash on the same document is not a reload; start from a blank page so every
    // page gets its own document (React logs each warning once per document).
    await page.goto('about:blank');
    await page.goto(`/#${hashPath}`);
    await settle(page);
}

export async function settle(page: Page) {
    await page.waitForLoadState('networkidle');
    await page.locator('.blinking, .lds-ellipsis').first().waitFor({ state: 'detached', timeout: 15_000 }).catch(() => undefined);
    await page.evaluate(() => document.fonts.ready.then(() => undefined));
    // echarts animates its charts for about a second.
    await page.waitForTimeout(1500);
    await page.waitForLoadState('networkidle');
}

export function screenshotPath(lang: Lang, id: string) {
    return path.join(SCREENSHOT_DIR, lang, `${id}.png`);
}

export async function screenshot(page: Page, lang: Lang, id: string) {
    await page.screenshot({ path: screenshotPath(lang, id), fullPage: true, animations: 'disabled', caret: 'hide' });
}

function recordApi(page: Page) {
    if (!process.env.RECORD_API) return;
    fs.mkdirSync(API_RECORD_DIR, { recursive: true });
    page.on('response', async (response) => {
        const request = response.request();
        if (!response.url().startsWith(`${APP_URL}/api/`) || request.method() === 'OPTIONS') return;
        let body: unknown = null;
        try {
            body = await response.json();
        } catch {
            return;
        }
        const name = `${Date.now()}-${Math.random().toString(36).slice(2)}.json`;
        fs.writeFileSync(
            path.join(API_RECORD_DIR, name),
            JSON.stringify({ method: request.method(), url: response.url().slice(APP_URL.length), status: response.status(), body }),
        );
    });
}

export const test = base.extend<{ lang: Lang; errors: ErrorLog; adminLogin: LoginData }>({
    lang: ['en', { option: true }],
    page: async ({ page }, use) => {
        // Start at a fixed moment, but let time run: with setFixedTime, Date never moves, and
        // echarts (which times its animation with Date) stays at its first, empty frame.
        await page.clock.install({ time: FIXED_TIME });
        recordApi(page);
        await use(page);
    },
    errors: async ({ page, lang }, use) => {
        await use(new ErrorLog(page, lang));
    },
    adminLogin: async ({ request, lang }, use) => {
        await use(await adminLoginData(request, lang));
    },
});

export { expect };

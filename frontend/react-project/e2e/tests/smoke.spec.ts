// Browser smoke run (docs/plan-react-upgrade.md, step 0): every page in English and Nepali,
// the main interactive parts once, a full-page screenshot of each, and no console errors or
// uncaught exceptions beyond tests/known-problems.ts.

import { KNOWN_BACKEND_PROBLEMS } from './known-problems';
import { apiLogin, expect, openPage, presetStorage, screenshot, screenshotPath, settle, storedLang, test } from './fixtures';
import { ADMIN, ALL_PAGES, AUTH_PAGES, fillPath, LANGS, SUPERUSER } from './pages';

/** The first sidebar entry in each language (src/i18n/locale/sidebar). */
const SIDEBAR_HOME = { en: 'Home', nep: 'होम' };

for (const lang of LANGS) {
    test.describe(`${lang}`, () => {
        test.use({ lang });

        for (const appPage of ALL_PAGES) {
            test(`page ${appPage.id}`, async ({ page, errors, adminLogin }, testInfo) => {
                await presetStorage(page, lang, appPage.auth ? adminLogin : undefined);
                errors.pageId = appPage.id;
                const hashPath = fillPath(appPage.path, lang);
                await openPage(page, hashPath);

                // Still on the page asked for (no redirect to the login or not-found page),
                // and no error boundary.
                expect(new URL(page.url()).hash).toBe(`#${hashPath}`);
                await expect(page.locator('.error-boundary--container')).toHaveCount(0);
                if (appPage.id !== 'login') {
                    await expect(page.locator('aside.sidebar')).toBeVisible();
                }
                // Every API call uses this page's language in its <lang> segment.
                const otherLang = lang === 'en' ? 'nep' : 'en';
                const wrongLang = await page.evaluate(
                    (other) => performance.getEntriesByType('resource').map((e) => e.name).filter((n) => n.includes(`/${other}/`)),
                    otherLang,
                );
                expect(wrongLang, `API calls with /${otherLang}/`).toEqual([]);

                await screenshot(page, lang, appPage.id);
                errors.check(testInfo);
            });
        }

        test('login through the login page', async ({ page, errors }, testInfo) => {
            await presetStorage(page, lang);
            errors.pageId = 'login';
            await openPage(page, '/login');
            await page.fill('input[name=username]', ADMIN[lang].username);
            await page.fill('input[name=password]', 'Contract-pass-123');
            await page.click('form button');
            await expect(page).toHaveURL(/#\/auth\/home$/);
            errors.pageId = 'auth-home';
            await settle(page);
            await expect(page.locator('header .username')).toHaveText(`Admin ${lang}`);
            errors.check(testInfo);
        });

        test('old tap details address', async ({ page, errors, adminLogin }, testInfo) => {
            // Links from before React Router 7 still open the same details.
            await presetStorage(page, lang, adminLogin);
            errors.pageId = 'auth-taps-detail';
            const deviceId = ADMIN[lang].deviceId;
            await openPage(page, `/auth/taps?device=${deviceId}`);
            expect(new URL(page.url()).hash).toBe(`#/auth/taps/${deviceId}`);
            await expect(page.locator('.taps-page .tap-detail')).toBeVisible();
            errors.check(testInfo);
        });

        test('language switch in the header', async ({ page, errors }, testInfo) => {
            // Start in the other language and switch to this one with the app's own flag button.
            const from = lang === 'en' ? 'nep' : 'en';
            await presetStorage(page, from);
            errors.pageId = 'public-home';
            await openPage(page, `/scheme/${ADMIN[lang].slug}/home`);
            const langCalls: string[] = [];
            page.on('request', (r) => {
                if (r.url().includes(`/${lang}/`)) langCalls.push(r.url());
            });
            await page.locator('header img.header-img').click();
            await settle(page);
            expect(await storedLang(page)).toBe(lang);
            expect(langCalls.length, `API calls with /${lang}/ after switching`).toBeGreaterThan(0);
            await expect(page.locator('aside.sidebar .list-sidebar li').first()).toHaveText(SIDEBAR_HOME[lang]);
            errors.check(testInfo);
        });

        test('interactive parts', async ({ page, errors, adminLogin }, testInfo) => {
            await presetStorage(page, lang, adminLogin);

            // Errors while a page loads belong to that page; errors after a click to the ui-* part.
            errors.pageId = 'auth-home';
            await openPage(page, '/auth/home');

            // Dropdown: the user menu in the header.
            errors.pageId = 'ui-dropdown';
            await page.locator('header .auth').click();
            await expect(page.locator('header .dropdown-menu.show')).toBeVisible();
            await screenshot(page, lang, 'ui-dropdown');
            await page.locator('header .auth').click();
            await expect(page.locator('header .dropdown-menu.show')).toHaveCount(0);

            // UncontrolledCollapse: the Finance group in the sidebar.
            errors.pageId = 'ui-collapse';
            await page.locator('aside.sidebar #finance').click();
            await expect(page.locator('aside.sidebar .menu__collapsable-sub.show').first()).toBeVisible();
            await page.waitForTimeout(500);
            await screenshot(page, lang, 'ui-collapse');

            // Modal: edit the general information; date picker inside it.
            errors.pageId = 'ui-modal';
            await page.locator('.generalCard', { has: page.locator('.generalCard-header .action') }).first()
                .locator('.generalCard-header .action').click();
            const modal = page.locator('.modal.show');
            await expect(modal).toBeVisible();
            await page.waitForTimeout(500);
            await screenshot(page, lang, 'ui-modal');

            errors.pageId = 'ui-datepicker';
            await modal.locator('.react-datepicker__input-container input').first().click();
            await expect(page.locator('.react-datepicker')).toBeVisible();
            await screenshot(page, lang, 'ui-datepicker');
            await page.keyboard.press('Escape');

            // A form in a modal (Bootstrap form controls, an input group and a native select): add an
            // issue log.
            errors.pageId = 'auth-component-logs';
            await openPage(page, '/auth/component-logs');
            errors.pageId = 'ui-form';
            await page.locator('.tab-pane.active button.custom-btn').first().click();
            await expect(page.locator('.modal.show select[name="interval_unit"]')).toBeVisible();
            await page.waitForTimeout(500);
            await screenshot(page, lang, 'ui-form');
            await page.keyboard.press('Escape');
            await expect(page.locator('.modal.show')).toHaveCount(0);

            // Tooltip: the print button on the public supply visualization.
            errors.pageId = 'public-supply-visualization';
            await openPage(page, `/scheme/${ADMIN[lang].slug}/supply-visualization`);
            errors.pageId = 'ui-tooltip';
            await page.locator('#printData').first().hover();
            await expect(page.locator('.tooltip.show')).toBeVisible();
            await expect(page.locator('.tooltip.show')).toContainText('Print');
            await screenshot(page, lang, 'ui-tooltip');
            await page.mouse.move(0, 0);

            // Print (react-to-print): the button copies the card into a print frame.
            errors.pageId = 'ui-print';
            await page.evaluate(() => {
                (window as any).printFrames = [];
                new MutationObserver((mutations) => mutations.forEach((m) => m.addedNodes.forEach((node) => {
                    if (node instanceof HTMLIFrameElement) (window as any).printFrames.push(node.id);
                }))).observe(document.body, { childList: true });
            });
            await page.locator('#printData').first().click();
            await expect.poll(() => page.evaluate(() => (window as any).printFrames)).toContain('printWindow');

            // react-select: the parameter selects on the public quality test results.
            errors.pageId = 'public-quality-test-results';
            await openPage(page, `/scheme/${ADMIN[lang].slug}/quality-test-results`);
            errors.pageId = 'ui-select';
            // By react-select's element ids: the emotion class labels (css-…-control) only exist in
            // development builds, and this also runs against the production build behind nginx.
            await page.locator('input[id^="react-select-"][id$="-input"]').first().click();
            const option = page.locator('[id^="react-select-"][id*="-option-"]').first();
            await expect(option).toBeVisible();
            await screenshot(page, lang, 'ui-select');
            await option.click();
            await settle(page);

            // Lightbox (components/React/ImageLightbox): a component picture on the public asset
            // components page opens large, and Escape closes it.
            errors.pageId = 'public-asset-components';
            await openPage(page, `/scheme/${ADMIN[lang].slug}/asset-components`);
            errors.pageId = 'ui-lightbox';
            await page.locator('.component-image-wrapper img').first().click();
            await expect(page.locator('.yarl__portal_open .yarl__slide_current img')).toBeVisible();
            await page.waitForTimeout(500);
            await screenshot(page, lang, 'ui-lightbox');
            await page.keyboard.press('Escape');
            await expect(page.locator('.yarl__portal')).toHaveCount(0);

            // Charts (components/UI/Charts/General) follow the size of their box. (At this width the
            // layout changes and the chart's box gets wider, not narrower.)
            errors.pageId = 'public-supply-visualization';
            await openPage(page, `/scheme/${ADMIN[lang].slug}/supply-visualization`);
            const chartBox = page.locator('[_echarts_instance_]').first();
            const chartSizes = () => chartBox.evaluate((el) => ({ box: el.clientWidth, canvas: el.querySelector('canvas')!.clientWidth }));
            const before = await chartSizes();
            expect(before.canvas).toBe(before.box);
            const viewport = page.viewportSize()!;
            await page.setViewportSize({ width: viewport.width - 200, height: viewport.height });
            await expect.poll(async () => { const now = await chartSizes(); return now.box !== before.box && now.canvas === now.box; }).toBe(true);
            await page.setViewportSize(viewport);

            errors.check(testInfo);
        });
    });
}

test('toasts', async ({ page, errors }, testInfo) => {
    // The app's four kinds of toast (components/React/ToastNotifier): the pages call
    // toast.success/toast.error, the API helpers SuccessToast/FailToast. No page shows one
    // without changing data, so they are called directly through the Vite dev server's module URL
    // (the same module instance as the app's). Not possible against a production build.
    await presetStorage(page, 'en');
    errors.pageId = 'ui-toasts';
    await openPage(page, '/login');
    const devServer = await page.evaluate(() => !!document.querySelector('script[src="/@vite/client"]'));
    test.skip(!devServer, 'needs the Vite dev server');

    await page.evaluate(async () => {
        const notifier = await import('/src/components/React/ToastNotifier/ToastNotifier.tsx' as string);
        notifier.default.success('Saved successfully');
        notifier.default.error('Could not save: the name is already in use');
        notifier.SuccessToast('Data has been updated');
        notifier.FailToast('Server could not be reached.');
    });
    const container = page.locator('.Toastify__toast-container');
    await expect(container.locator('.Toastify__toast')).toHaveCount(4);
    // Hovering pauses the toasts: they close when their progress animation ends, so the
    // screenshot can't fast-forward animations. Wait for the entry animation to finish.
    await container.hover();
    await page.waitForTimeout(1500);
    await container.screenshot({ path: screenshotPath('en', 'ui-toasts'), animations: 'allow', caret: 'hide' });
    errors.check(testInfo);
});

test.describe('superuser', () => {
    test('pages as the superuser', async ({ page, request, errors }, testInfo) => {
        const response = await apiLogin(request, SUPERUSER);
        if (response.status() === 500) {
            testInfo.annotations.push({ type: 'known problem', description: KNOWN_BACKEND_PROBLEMS.superuserWebLogin });
            test.skip(true, KNOWN_BACKEND_PROBLEMS.superuserWebLogin);
        }
        // If the backend lets the superuser in one day, the panel pages must work for it too.
        expect(response.status()).toBe(200);
        await presetStorage(page, 'en', await response.json());
        for (const appPage of AUTH_PAGES) {
            errors.pageId = appPage.id;
            await openPage(page, appPage.path);
            await expect(page.locator('.error-boundary--container')).toHaveCount(0);
            await screenshot(page, 'en', `superuser-${appPage.id}`);
        }
        errors.check(testInfo);
    });
});

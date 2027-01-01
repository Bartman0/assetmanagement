// The pages of the web app, from src/routes/routes.ts. The app uses a HashRouter, so every
// URL is http://frontend:5173/#<path>.

export type Lang = 'en' | 'nep';
export const LANGS: Lang[] = ['en', 'nep'];

/** Demo data (backend asset_management_system/demo_data.py): one scheme admin per scheme. */
export const PASSWORD = 'Contract-pass-123';
export const ADMIN: Record<Lang, { username: string; slug: string; deviceId: string }> = {
    en: { username: 'admin_en', slug: 'contract-en', deviceId: '00000000-0000-0000-0000-000000000102' },
    nep: { username: 'admin_nep', slug: 'contract-nep', deviceId: '00000000-0000-0000-0000-000000000103' },
};
export const SUPERUSER = 'contract_super';

/** A fixed moment inside the demo data's period: date-dependent pages look the same every run. */
export const FIXED_TIME = new Date('2025-09-30T09:00:00Z');

export interface AppPage {
    /** Unique id, also the screenshot file name. */
    id: string;
    /** Hash path; {slug} and {device} are filled in per language. */
    path: string;
    /** Needs a logged-in scheme admin. */
    auth: boolean;
}

export const PUBLIC_PAGES: AppPage[] = [
    'home',
    'cash-book',
    'visualization',
    'cost-visualization',
    'asset-components',
    'supply-visualization',
    'quality-test-results',
].map((p) => ({ id: `public-${p}`, path: `/scheme/{slug}/${p}`, auth: false }));

export const AUTH_PAGES: AppPage[] = [
    'home',
    'tarrif-rates',
    'other-expense',
    'inflation-parameters',
    'cash-book',
    'manage-categories',
    'asset-components',
    'component-logs',
    'quality-test-parameters',
    'update-notification',
    'water-quality-test',
    'water-supply-record',
    'taps',
].map((p) => ({ id: `auth-${p}`, path: `/auth/${p}`, auth: true }));

export const OTHER_PAGES: AppPage[] = [
    { id: 'login', path: '/login', auth: false },
    // Without a session "/" is the not-found page (the Dashboard route's catch-all).
    { id: 'not-found', path: '/', auth: false },
    // The tap detail view of /auth/taps (before React Router 7: /auth/taps?device={device},
    // which now redirects here; see the "old tap details address" test).
    { id: 'auth-taps-detail', path: '/auth/taps/{device}', auth: true },
];

export const ALL_PAGES: AppPage[] = [...OTHER_PAGES, ...PUBLIC_PAGES, ...AUTH_PAGES];

export function fillPath(path: string, lang: Lang): string {
    return path.replace('{slug}', ADMIN[lang].slug).replace('{device}', ADMIN[lang].deviceId);
}

// Page smoke tests (docs/plan-react-upgrade.md, step 0): every route in routes/routes.ts is
// rendered through the real App, in English and in Nepali, with the API answered from recorded
// demo-data responses (api-mock.ts). A test fails when the page crashes (error boundary,
// unhandled rejection), when it redirects away, or on a console.error that is not in
// known-problems.ts.
//
// Every page runs in its own worker process (one Vitest project per page, vite.config.mts): React
// logs each warning only once per module instance, and Vitest can't load React (a CommonJS
// package outside the module graph it controls) afresh within one process. So every page reports
// all of its own warnings. global-setup.ts prints the combined known-problems summary.
import React from "react";
import fs from "fs";
import path from "path";
import { format } from "util";
import appRoutes from "routes/routes";
import { findKnownProblem } from "./known-problems";

// The mock also exports the api-mock module's apiState, so the test reads the same instance the
// app's requests count in.
vi.mock("services/api-request/api-request", async () => {
  const { mockApiRequest, apiState } = await import("./api-mock");
  return { default: mockApiRequest, apiState };
});

// jsdom has no canvas: echarts would fail on getContext. The browser smoke run covers charts.
vi.mock("echarts", () => {
  const chart = { clear() {}, setOption() {}, dispose() {}, resize() {}, on() {}, off() {} };
  return { init: () => chart, registerTheme() {}, getInstanceByDom: () => undefined };
});

vi.setConfig({ testTimeout: 30000 });

// A fixed "now" inside the demo data's period (as in the browser smoke run), so date-dependent
// requests match the recorded fixtures. Only Date is replaced; timers stay real.
const FIXED_NOW = new Date("2025-09-30T09:00:00Z").getTime();
const RealDate = Date;
class FixedDate extends RealDate {
  constructor(...args: any[]) {
    if (args.length === 0) {
      super(FIXED_NOW);
    } else {
      // @ts-ignore: spread into the Date constructor
      super(...args);
    }
  }
  static now() {
    return FIXED_NOW;
  }
}
beforeAll(() => {
  (global as any).Date = FixedDate;
});
afterAll(() => {
  (global as any).Date = RealDate;
});

const LANGS = ["en", "nep"];
const SLUG: { [lang: string]: string } = { en: "contract-en", nep: "contract-nep" };

/** Shaped like the web-login answer that the app stores; only the token's shape is checked. */
const loginData = (lang: string) => ({
  id: lang === "en" ? 2 : 4,
  username: `admin_${lang}`,
  name: `Admin ${lang}`,
  tokens: { access: "test.access.token", refresh: "test.refresh.token" },
  water_scheme: `Contract ${lang.toUpperCase()}`,
  slug: SLUG[lang],
});

/** Every route of routes.ts: the top-level ones and the Dashboard's children. */
const routes: { path: string; auth: boolean }[] = [];
appRoutes.forEach((route) => {
  if (route.children) {
    route.children.forEach((child) => routes.push({ path: child.path!, auth: child.type === "authorized" }));
  } else {
    routes.push({ path: route.path!, auth: false });
  }
});

/** The address that opens a route: optional segments left out, and "/" for the catch-all. */
const pagePath = (routePath: string, lang: string) =>
  routePath === "*" ? "/" : routePath.replace(":scheme", SLUG[lang]).replace(/\/:[^/]+\?/g, "");

/** Every page in both languages; SMOKE_PAGE (set per Vitest project) picks one of them. */
const PAGES = LANGS.flatMap((lang) => routes.map((route) => ({ lang, route })));
const SMOKE_PAGE = process.env.SMOKE_PAGE;
if (SMOKE_PAGE !== undefined && PAGES.length !== Number(process.env.SMOKE_PAGES)) {
  throw new Error(`routes.ts gives ${PAGES.length} pages in ${LANGS.length} languages: set SMOKE_PAGES in vite.config.mts to ${PAGES.length}`);
}
const MY_PAGES = SMOKE_PAGE === undefined ? PAGES : [PAGES[Number(SMOKE_PAGE)]];

const seenKnown = new Set<string>();
const allUnmatched = new Set<string>();

afterAll(() => {
  // For the summary of global-setup.ts.
  if (process.env.SMOKE_RESULTS) {
    fs.mkdirSync(process.env.SMOKE_RESULTS, { recursive: true });
    fs.writeFileSync(
      path.join(process.env.SMOKE_RESULTS, `${SMOKE_PAGE ?? "all"}.json`),
      JSON.stringify({ seen: [...seenKnown], unmatched: [...allUnmatched] })
    );
  }
});

describe.each(LANGS.filter((lang) => MY_PAGES.some((p) => p.lang === lang)))("%s", (lang) => {
  const here = MY_PAGES.filter((p) => p.lang === lang).map((p) => p.route);
  test.each(here.map((r): [string, typeof r] => [r.path, r]))("route %s", async (_name, route) => {
    const hashPath = pagePath(route.path, lang);

    window.localStorage.clear();
    // The keys and encoding the app uses (store/modules/i18n, services/jwt-token).
    window.localStorage.setItem(btoa(btoa("i18n")), btoa(btoa(lang)));
    if (route.auth) {
      window.localStorage.setItem(btoa(btoa("access_token")), JSON.stringify(loginData(lang)));
    }
    window.location.hash = `#${hashPath}`;

    const errors: string[] = [];
    const consoleError = vi.spyOn(console, "error").mockImplementation((...args: any[]) => {
      errors.push(format(...args));
    });
    // The app logs every API response; keep the test output readable.
    const consoleLog = vi.spyOn(console, "log").mockImplementation(() => {});
    const consoleWarn = vi.spyOn(console, "warn").mockImplementation(() => {});
    const onRejection = (reason: unknown) => errors.push(`Unhandled rejection: ${format(reason)}`);
    process.on("unhandledRejection", onRejection);

    // "pure": the main entry would register an afterEach hook, which can't be done inside a test.
    const { render, act, cleanup } = await import("@testing-library/react/pure");
    const { Provider } = await import("react-redux");
    const { HashRouter } = await import("react-router");
    const { HelmetProvider } = await import("react-helmet-async");
    const { legacy_createStore: createStore, applyMiddleware } = await import("redux");
    const { thunk } = await import("redux-thunk");
    const SimpleReactLightbox = (await import("simple-react-lightbox")).default;
    const rootReducer = (await import("store/root-reducer")).default;
    const App = (await import("App")).default;
    const { apiState } = (await import("services/api-request/api-request")) as any;

    try {
      const store = createStore(rootReducer, applyMiddleware(thunk));
      // As in index.tsx: StrictMode runs effects twice in development, to find effects that
      // misbehave when React mounts a component again.
      render(
        <React.StrictMode>
          <HelmetProvider>
            <SimpleReactLightbox>
              <Provider store={store}>
                <HashRouter>
                  <App />
                </HashRouter>
              </Provider>
            </SimpleReactLightbox>
          </HelmetProvider>
        </React.StrictMode>
      );

      // Wait until lazy pages are loaded and no API call is pending for a while.
      let quiet = 0;
      for (let i = 0; i < 400 && quiet < 5; i += 1) {
        await act(async () => {
          await new Promise((resolve) => setTimeout(resolve, 5));
        });
        const busy = apiState.pending > 0 || document.querySelector(".blinking");
        quiet = busy ? 0 : quiet + 1;
      }
      apiState.unmatched.forEach((key: string) => allUnmatched.add(key));

      expect(window.location.hash).toBe(`#${hashPath}`);
      expect(document.querySelector(".error-boundary--container")).toBeNull();
      // Every page but the login page shows the menu.
      expect(document.querySelector("aside.sidebar") !== null).toBe(route.path !== "/login");

      const unexpected = errors.filter((message) => {
        const known = findKnownProblem(route.path, lang, message);
        if (known) seenKnown.add(known.id);
        return !known;
      });
      expect(unexpected.map((m) => m.split("\n").slice(0, 3).join(" "))).toEqual([]);
    } finally {
      cleanup();
      process.removeListener("unhandledRejection", onRejection);
      consoleError.mockRestore();
      consoleLog.mockRestore();
      consoleWarn.mockRestore();
    }
  });
});

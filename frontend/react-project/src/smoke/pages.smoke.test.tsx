// Page smoke tests (docs/plan-react-upgrade.md, step 0): every route in routes/routes.ts is
// rendered through the real App, in English and in Nepali, with the API answered from recorded
// demo-data responses (api-mock.ts). A test fails when the page crashes (error boundary,
// unhandled rejection), when it redirects away, or on a console.error that is not in
// known-problems.ts.
import { format } from "util";
import appRoutes from "routes/routes";
import { findKnownProblem, KNOWN_PROBLEMS } from "./known-problems";

jest.mock("services/api-request/api-request", () => {
  const { mockApiRequest } = require("./api-mock");
  return { __esModule: true, default: mockApiRequest };
});

// jsdom has no canvas: echarts would fail on getContext. The browser smoke run covers charts.
jest.mock("echarts", () => {
  const chart = { clear() {}, setOption() {}, dispose() {}, resize() {}, on() {}, off() {} };
  return { __esModule: true, init: () => chart, registerTheme() {}, getInstanceByDom: () => undefined };
});

jest.setTimeout(30000);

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
    route.children.forEach((child: any) => routes.push({ path: child.path, auth: child.type === "authorized" }));
  } else {
    routes.push({ path: route.path, auth: false });
  }
});

const seenKnown = new Set<string>();
const allUnmatched = new Set<string>();

afterAll(() => {
  const notSeen = KNOWN_PROBLEMS.filter((p) => !seenKnown.has(p.id)).map((p) => p.id);
  const lines = [`Known problems seen: ${seenKnown.size} of ${KNOWN_PROBLEMS.length}.`];
  if (notSeen.length) lines.push(`Not seen (fixed? remove them): ${notSeen.join(", ")}`);
  if (allUnmatched.size) lines.push(`API calls without a fixture (answered 404): ${[...allUnmatched].sort().join(", ")}`);
  // eslint-disable-next-line no-console
  console.info(lines.join("\n"));
});

describe.each(LANGS)("%s", (lang) => {
  test.each(routes.map((r): [string, typeof r] => [r.path, r]))("route %s", async (_name, route) => {
    const hashPath = route.path.replace(":scheme", SLUG[lang]);

    // A fresh module registry per test: React logs each warning only once per module
    // instance, so this attributes every warning to each page that causes it.
    jest.resetModules();
    window.localStorage.clear();
    // The keys and encoding the app uses (store/modules/i18n, services/jwt-token).
    window.localStorage.setItem(btoa(btoa("i18n")), btoa(btoa(lang)));
    if (route.auth) {
      window.localStorage.setItem(btoa(btoa("access_token")), JSON.stringify(loginData(lang)));
    }
    window.location.hash = `#${hashPath}`;

    const errors: string[] = [];
    const consoleError = jest.spyOn(console, "error").mockImplementation((...args: any[]) => {
      errors.push(format(...args));
    });
    // The app logs every API response; keep the test output readable.
    const consoleLog = jest.spyOn(console, "log").mockImplementation(() => {});
    const consoleWarn = jest.spyOn(console, "warn").mockImplementation(() => {});
    const onRejection = (reason: unknown) => errors.push(`Unhandled rejection: ${format(reason)}`);
    process.on("unhandledRejection", onRejection);

    // Used by the JSX below (classic runtime: DISABLE_NEW_JSX_TRANSFORM in .env).
    const React = require("react");
    // "pure": the main entry would register an afterEach hook, which can't be done inside a test.
    const { render, act, cleanup } = require("@testing-library/react/pure");
    const { Provider } = require("react-redux");
    const { HashRouter } = require("react-router-dom");
    const { createStore, applyMiddleware } = require("redux");
    const thunk = require("redux-thunk").default;
    const SimpleReactLightbox = require("simple-react-lightbox").default;
    const rootReducer = require("store/root-reducer").default;
    const App = require("App").default;
    const { apiState } = require("./api-mock");

    try {
      const store = createStore(rootReducer, applyMiddleware(thunk));
      render(
        <SimpleReactLightbox>
          <Provider store={store}>
            <HashRouter>
              <App />
            </HashRouter>
          </Provider>
        </SimpleReactLightbox>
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

// Build, development server and unit tests of the web app (Vite 8 + Vitest).
//
//   npm start       development server on port 5173 (all interfaces); it forwards the backend's
//                   paths (/api, /media, ...) to API_PROXY_TARGET, default http://localhost:8000
//   npm run build   production build in dist/ (served by nginx, which forwards /api/ to Django)
//   npm test        Vitest (jsdom); `npx vitest run` for a single run
//
// The app calls the API on its own origin (/api/v1/...), so no backend address is built in.
//
// Environment, read when the dev server starts (not built into the app):
//   API_PROXY_TARGET    the backend the dev server forwards to
//   DEV_ALLOWED_HOSTS   comma-separated host names the dev server answers besides localhost and
//                       IP addresses (Vite refuses other Host headers), e.g. a compose service name
// .env variables that start with REACT_APP_ reach the app as import.meta.env.REACT_APP_* and
// index.html as %REACT_APP_*% (envPrefix below; the names date from Create React App).
//
// package.json has no "type": "module" on purpose (hence .mts/.mjs for the config files): with
// it, Vite gives a default import of a CommonJS package its whole module.exports, ignoring
// __esModule, and e.g. `import ReactToPrint from "react-to-print"` gets an object.
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";
import { configDefaults, defineConfig } from "vitest/config";

const root = fileURLToPath(new URL(".", import.meta.url));
const apiTarget = process.env.API_PROXY_TARGET || "http://localhost:8000";

// Paths that belong to Django, as nginx forwards them in production. No changeOrigin: Django
// sees the browser's Host header, so the absolute media URLs it builds point back through here.
const backendPaths = ["/api", "/media", "/static", "/admin", "/main-config", "/help", "/schema", "/swagger", "/redoc"];

// The page smoke tests (src/smoke) run one page per worker process, one Vitest project each, so
// that React reports every warning on every page (it logs each warning once per process). This is
// the number of routes in routes.ts times the two languages; the test says when it is wrong.
const SMOKE_PAGES = 44;
// Where each page's worker leaves the known problems it saw, for src/smoke/global-setup.ts.
// Set here, in the main process, so the workers inherit it.
process.env.SMOKE_RESULTS ??= join(tmpdir(), `ams-smoke-${process.pid}`);

export default defineConfig({
  plugins: [react()],
  envPrefix: "REACT_APP_",
  resolve: {
    // tsconfig.json maps "*" to src/*, so imports like "store/..." or "components/..." work.
    tsconfigPaths: true,
    alias: [{ find: /^process$/, replacement: join(root, "src/shims/process-browser.ts") }],
  },
  css: {
    preprocessorOptions: {
      scss: {
        // App.scss imports "src/components/..." relative to the project root (node-sass looked
        // in the working directory).
        loadPaths: [root],
        // Bootstrap 4's SCSS and this app's SCSS use @import, / for division and global colour
        // functions; Dart Sass 1.x still compiles them but warns at every use. Bootstrap 4 can't
        // move to @use, so these warnings are silenced until Bootstrap 5 (step 5 of the plan).
        quietDeps: true,
        silenceDeprecations: ["import", "global-builtin", "color-functions", "slash-div", "if-function"],
      },
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    host: true,
    allowedHosts: process.env.DEV_ALLOWED_HOSTS ? process.env.DEV_ALLOWED_HOSTS.split(",") : [],
    proxy: Object.fromEntries(backendPaths.map((path) => [path, { target: apiTarget }])),
    // Transform the app while the browser is still on its way, so the first page is quicker.
    warmup: { clientFiles: ["./src/index.tsx"] },
  },
  optimizeDeps: {
    // Scan every source file for dependencies at start-up. Otherwise a lazily loaded page can
    // bring a dependency that was not pre-bundled yet, and Vite reloads the page mid-test.
    entries: ["index.html", "src/**/*.{ts,tsx,js,jsx}", "!src/**/*.test.{ts,tsx}", "!src/smoke/**", "!src/utils/tests/**"],
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
  test: {
    environment: "jsdom",
    // describe/test/expect/vi without imports, as with Jest; Testing Library's automatic
    // cleanup also needs the global afterEach.
    globals: true,
    setupFiles: ["./src/setupTests.ts"],
    projects: [
      {
        extends: true,
        test: {
          name: "unit",
          include: ["src/**/*.test.{ts,tsx}"],
          exclude: [...configDefaults.exclude, "src/smoke/**"],
        },
      },
      ...Array.from({ length: SMOKE_PAGES }, (_, page) => ({
        extends: true as const,
        test: {
          name: `smoke ${page + 1}`,
          include: ["src/smoke/pages.smoke.test.tsx"],
          env: { SMOKE_PAGE: String(page), SMOKE_PAGES: String(SMOKE_PAGES) },
          // Only the first smoke project prints the summary of all of them.
          ...(page === 0 ? { globalSetup: ["./src/smoke/global-setup.ts"] } : {}),
        },
      })),
    ],
  },
});

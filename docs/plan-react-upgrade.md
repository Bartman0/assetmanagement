# Plan: upgrade the web app to a current React

**Status: steps 0–7 built (branches `feature/react-upgrade-step0` to `-step7`, 2026-12-31 and 2027-01-01); the React 19 release (steps 6–7) still needs the click-through in English and Nepali (decision 6).** Written on 2026-12-31. Goal: the React web app (`frontend/react-project`) runs on React 19 with a maintained build chain, current libraries and a current Node LTS. Users should see the same app afterwards; the only intended visual changes are the small ones the move to Bootstrap 5 brings.

## Summary

- Today the web app uses React 17.0 from 2020, built with Create React App 4 (webpack 4), TypeScript 4.5 and node-sass 4.14. node-sass only works on Node 14 or older; the Dockerfile uses Node 13. Most libraries are three to six major versions behind.
- The target is React 19.3 built with Vite, TypeScript 6.0, Sass 1.x and Node 26 LTS, with every library at a version that supports React 19.
- **React 19 forces Bootstrap 5.** The app's UI kit, reactstrap 8, crashes under React 19 (it uses `findDOMNode`, which React 19 removed). reactstrap 9 works, but is built for Bootstrap 5. See *What was checked*.
- The work is split into eight steps. Each one is a separate branch and release, and the app works after each step. Every step after step 0 has to keep the step 0 checks green.
- The largest steps are the build chain (step 1), React Router 5 → 7 (step 3) and Bootstrap 4 → 5 (step 5).
- **Not in scope:** rewriting Redux to Redux Toolkit, replacing Formik, or a redesign.

## What exists now

Counted in `frontend/react-project/src` on 2026-12-31:

- **Code size:** 347 TypeScript files and 54 SCSS files.
- **Entry point:** `src/index.tsx` uses `ReactDOM.render`. That still works in React 18 (with a warning), but React 19 removed it.
- **Components:**
  - 3 class components, among them `ErrorBoundary`.
  - `defaultProps` on 2 function components (`StyledSelect`, `CreatableSelect`).
  - `propTypes` in 2 files.
  - No string refs, no `findDOMNode`, and no legacy lifecycles in the app's own code.
- **Redux:**
  - `connect()` in 94 files and `useSelector`/`useDispatch` in 22.
  - The store, reducers and thunks follow one pattern (`initDefaultAction`, `actionNames`).
- **React Router 5:**
  - Route config in `src/routes/routes.ts`, plus a `PrivateRoute`.
  - Router APIs appear in 18 files: `Switch`/`Redirect`, `useHistory`, `withRouter`, `RouteComponentProps`, `Link`, `NavLink`, `useLocation`.
  - `PrivateRoute` doesn't pass route parameters, which is why phase 7 of the MQTT plan used `?device=` and not `/:deviceId`.
- **reactstrap 8 on Bootstrap 4:**
  - Imported in 35 files: Table, Nav, NavItem, NavLink, TabContent, TabPane, Row, Col, UncontrolledCollapse, UncontrolledTooltip, Modal, Dropdown, Button and Alert.
  - Bootstrap 4 classes that change in Bootstrap 5:

    | Class | Hits | Files |
    |---|---|---|
    | `ml-`/`mr-`/`pl-`/`pr-` | 236 | 46 |
    | `text-left`/`text-right` | 67 | 37 |
    | `form-group` | 170 | 37 |
    | `custom-select`/`custom-control`/… | 19 | 5 |
    | `form-row` | 2 | 2 |
    | `sr-only` | 1 | 1 |
    | `font-weight-` | 2 | 1 |

  - 18 SCSS files use Bootstrap variables or mixins, and `App.scss` imports Bootstrap's SCSS with `~bootstrap/...`.
- **Other libraries in use:**

  | Library | Files |
  |---|---|
  | i18next | 123 |
  | yup | 31 |
  | formik | 26 |
  | simple-react-lightbox | 4 |
  | react-select | 2 |
  | echarts | 2 |
  | axios | 2 |
  | react-datepicker | 1 |
  | react-toastify | 1 |
  | react-helmet | 1 |
  | react-to-print | 1 |

  - `hoist-non-react-statics` is installed but not used.
- **Environment:** `REACT_APP_API_ENDPOINT` and `REACT_APP_ENDPOINT` from `.env`, read through `env-cmd`. There are no `require()` calls and no `ReactComponent` SVG imports, which are the two usual problems when leaving Create React App.
- **Known defects before any upgrade:**
  - `react-helmet`, `react-to-print` and `simple-react-lightbox` are used but missing from `package.json` and the lockfiles.
  - `App.scss` imports `customCheckbox` and `customRadio` with the wrong case, which fails on Linux.
  - `App.test.tsx` fails (`rtlRender is not defined`).
  - There are two lockfiles: `package-lock.json` is current and `yarn.lock` is stale.
- **Tests:** only the four test suites from MQTT phase 7. Nothing covers the other pages.
- **Production:** `docker-compose.yml` runs the frontend container with `npm start`, the development server, on `node:13.12.0-alpine`. No optimised build is served.

## What was checked (2026-12-31)

- **Current versions** come from the npm registry: see the *Target versions* table.
- **reactstrap under React 19:**
  - I rendered the components the app uses in a throwaway container, with jsdom.
  - **reactstrap 8.10.1 on React 19.3:** Modal, Alert and UncontrolledCollapse crash with `findDOMNode is not a function`. Dropdown, Nav, Tabs and Table work.
  - **reactstrap 9.2.3 on React 19.3:** all of them work.
  - **UncontrolledTooltip:** it failed in every combination, React 18 included, so that's a limit of the test, not of React. Check it in a browser.
- **Sass:**
  - Sass 2.3 can't compile Bootstrap 4.6 or 5.3: Bootstrap's own SCSS fails with "Undefined operation". Sass 1.109 compiles both.
  - So the plan uses Sass 1.x until Bootstrap supports Sass 2.
- **Node:** Node 26 is the current LTS ("Lithium", 26.15). Node 24 is the previous one.
- **TypeScript:**
  - TypeScript 7.1 is the latest, but typescript-eslint 8 supports TypeScript up to 6.0. The plan uses 6.0.
  - TypeScript 6 deprecates `target: es5`, `baseUrl` and `moduleResolution: node`, which `tsconfig.json` uses now.
- **React Router:**
  - react-router 8 needs React 19.2.7 or later and Node 22.22 or later.
  - react-router-dom 7 works with React 18 and 19, so it can come before React 19.
- **react-leaflet:** 3.x is for React 17, 4.x for React 18 and 5.x for React 19.
  - Phase 7 pinned 3.1.0 only because webpack 4 can't parse newer code, so that pin goes away with step 1.
- **simple-react-lightbox:** it only accepts React 17 and has not changed since 2022, so it needs a replacement.

## Target versions

| Package | Now | Target | Step |
|---|---|---|---|
| Node (Docker and development) | 13 / 14 | 26 LTS | 1 |
| react-scripts (Create React App) | 4.0.2 | removed; Vite 8 + @vitejs/plugin-react 6 | 1 |
| node-sass | 4.14.1 | removed; sass 1.109 (not 2.x) | 1 |
| typescript | 4.5 | 6.0 (not 7 until typescript-eslint supports it) | 1 |
| Jest (via react-scripts) | 26 | Vitest 5 + jsdom | 1 |
| ESLint (eslint-config-react-app) | 7 | ESLint 10 flat config, typescript-eslint 8, eslint-plugin-react-hooks 7 | 1 |
| env-cmd, chalk, progress-bar-webpack-plugin, webpack-bundle-analyzer, web-vitals, hoist-non-react-statics | various | removed | 1 |
| react, react-dom, @types/react(-dom) | 17.0 / types 16 | 18.3, then 19.3 | 2, 6 |
| @testing-library/react | 11 | 16 (+ @testing-library/dom 10) | 2 |
| react-redux / redux / redux-thunk | 7 / 4 / 2 | 9 / 5 / 3 | 2 |
| react-i18next / i18next | 11 / 19 | 18 / 27 | 2 |
| react-leaflet / @react-leaflet/core | 3.1.0 / 1.0.2 | 4 / 2, then 5 / 3 | 2, 6 |
| react-router-dom | 5.2 | 7.18 | 3 |
| axios | 0.21 | 1.23 | 4 |
| react-toastify | 6 | 11 | 4 |
| react-select (+ @types/react-select) | 4 | 5 (has its own types) | 4 |
| react-datepicker | 3.3 | 9 | 4 |
| react-to-print | 2 | 3 | 4 |
| react-helmet | 6 | react-helmet-async 3 | 4 |
| simple-react-lightbox | 3.6.9-0 | yet-another-react-lightbox 3 | 4 |
| yup | 0.32 | 1.7 | 4 |
| echarts | 5 | 6 | 4 |
| formik, classnames, leaflet | 2.4 / 2.3 / 1.9 | stay | none |
| bootstrap / reactstrap | 4.5 / 8.7 | 5.3 / 9.2 | 5 |

## Decisions to make

1. **How production serves the app. Decided 2026-12-31:** an nginx container, which is also the only way in from outside. All other traffic stays on Docker's own internal networks, and only the ports that are really needed are published. See *Production layout*.
2. **Bootstrap 5 look. Decided 2026-12-31:** small visual differences are fine (spacing, form controls, focus rings). No restyling to match Bootstrap 4 pixel for pixel; the screenshot review looks for broken layouts, missing elements and unreadable text, not for small changes.
3. **React Router mode.** Use v7's declarative mode (`<BrowserRouter>`, `<Routes>`), which is the smallest change from v5 (recommended). Data routers and react-router 8 can come later. **Followed in step 3,** with one difference: the app keeps its `HashRouter`, so every address stays the same.
4. **Redux.** Keep `connect()` and the current store pattern (recommended); react-redux 9 still supports both. Moving to Redux Toolkit is a separate project. **Followed:** `connect()` stays, and the store uses `legacy_createStore` (step 2).
5. **One lockfile.** Keep `package-lock.json` and npm, and delete `yarn.lock`. Done in step 0, following the recommendation; not separately confirmed.
6. **Who clicks through.** Automated checks can't judge layout. Each release needs one person to click through the main pages in English and Nepali, using the screenshots from step 0 as the reference. Since step 5, the reference for the Bootstrap 5 look is `e2e/baseline-step5`. **Still to do** for the React 19 release (steps 6–7).

## Production layout (decision 1)

Today `docker-compose.yml` publishes three ports on the default network: Django on 8000, the web app's development server on 3000, and the test broker on 8883 (`sim` profile only). Every container can reach every other one, including the database.

### Containers and networks

| Service | Networks | Published ports | Needs the internet for |
|---|---|---|---|
| `nginx` (new; replaces `frontend`) | `edge`, `app` | **80** and **443**, nothing else | nothing |
| `web` (Django) | `app`, `data` | none (was 8000) | Firebase pushes |
| `celery` | `app`, `data` | none | Firebase pushes |
| `mqtt-ingest` | `app`, `data` | none | Practica's broker (outgoing only) |
| `db` (Postgres) | `data` | none | nothing |
| `redis` | `data` | none | nothing |

- **`edge`:** an ordinary bridge network that only nginx uses. Requests from outside arrive here and nowhere else.
- **`app`:** a bridge network for the services that nginx forwards to, or that need outgoing connections (Firebase, Practica's broker). It has no published ports, so nothing outside can open a connection to `web`, `celery` or `mqtt-ingest`.
- **`data`:** `internal: true`. Postgres and Redis can't reach the internet and can't be reached from it. Only `web`, `celery` and `mqtt-ingest` are on it, and nginx is not.

### What nginx does

| Path | Goes to |
|---|---|
| `/` | The built web app (`dist/` copied into the image). Unknown paths return `index.html`, so reloading `/auth/taps` works. |
| `/api/` | `web:8000`, used by the web app and the Android app |
| `/admin/` | `web:8000` |
| `/static/` | Django's `collectstatic` output (admin and API-docs assets), from a read-only shared volume |
| `/media/` | Uploaded photos, from a read-only shared volume. Django only serves these itself while `DEBUG` is on (`static(settings.MEDIA_URL, …)` in `urls.py`). |

- **Port 443:** HTTPS. Where the certificate comes from (Let's Encrypt or supplied) depends on the server; decide that when deploying.
- **Port 80:**
  - It redirects the web app to HTTPS.
  - It keeps serving `/api/` over plain HTTP for now. The Android app calls `http://<host>/api/v1/`, and redirecting would break the installed apps: POST requests don't survive a redirect, and cleartext would still be needed for the first request.
  - Switch `/api/` on port 80 to a redirect once an Android release uses HTTPS and older versions are no longer in use.
- **Security headers and limits:** `client_max_body_size` matching the photo uploads, `X-Forwarded-For`/`X-Forwarded-Proto` towards Django, and long caching for the hashed files in `dist/assets/` but none for `index.html`.

### Consequences for the apps

- **The API address is no longer needed at build time.** The web app and the API are served from the same address, so the web app calls the relative `/api/v1/`. `REACT_APP_API_ENDPOINT` goes away, and one image works for every environment. This removes the build-time address problem that the first version of this plan had.
- **Django settings:**
  - `CORS_ALLOW_ALL_ORIGINS` can go: same origin for the web app, and the Android app doesn't use CORS.
  - `ALLOWED_HOSTS = ['*']` becomes the real host name(s).
  - Add `SECURE_PROXY_SSL_HEADER` and `CSRF_TRUSTED_ORIGINS` for HTTPS behind the proxy.
- **Gunicorn:** Django still runs `runserver`. Running it on gunicorn behind nginx is already an open item in `plan-python-django-upgrade.md`. nginx works with either, but production should do both.

### Development

- `docker-compose.yml` gets the production layout above.
- The development extras move to `compose.dev.yml`, used with `docker compose -f docker-compose.yml -f compose.dev.yml up`:
  - bind mounts of the source;
  - `runserver`;
  - the Vite development server with hot reload;
  - published ports bound to `127.0.0.1` only (Vite 5173, Django 8000, and in the `sim` profile the test broker on 8883), so they aren't reachable from the network.
- The test broker's certificate is made for `localhost`, so tools on the developer's own machine keep working.

## Steps

### Step 0: safety net (no upgrades)

- **Repair the project:**
  - Add the three missing packages at the versions now installed (react-helmet 6.1.0, react-to-print 2.14.7, simple-react-lightbox 3.6.9-0).
  - Fix the case of the `customCheckbox`/`customRadio` imports.
  - Fix `App.test.tsx`.
  - Delete `yarn.lock` (decision 5).
- **Page smoke tests:** a test that renders every route (`/auth/...` and `/scheme/:scheme/...`) in English and Nepali with a mocked API. It fails on a crash or a console error.
- **Browser smoke run with screenshots:**
  - Playwright in Docker (`mcr.microsoft.com/playwright`), against the backend from `docker compose` with seeded demo data.
  - It logs in as a scheme admin, opens every page in both languages, opens the main dialogs (a modal, a collapse, a tooltip, a dropdown, a date picker, a select), and fails on console errors.
  - It saves screenshots as the visual baseline. This is the main guard for steps 1–7, because the agents doing the work can't see the screen.
- **One check script** (`frontend/react-project/scripts/check.sh`) that runs the type check, ESLint, the tests, the build and the browser smoke run.

**Done when:** the check script passes on the current versions and the baseline screenshots are stored.

**Built** (branch `feature/react-upgrade-step0`):
- **Repairs:**
  - the three missing packages are in `package.json` and `package-lock.json`, pinned at the installed versions; the lockfile diff only adds lines;
  - `yarn.lock` is deleted;
  - the `App.scss` imports are fixed, so the build works on Linux without workarounds;
  - `App.test.tsx` now tests that the login page shows without a session.
- **Demo data:** `manage.py seed_demo --not-production` fills an empty database with the API contract test's fixed data: two schemes, plus `contract_super`, `admin_en`, `admin_nep`, `care_en` and `care_nep` with one known password. It refuses a database that has schemes or users.
- **Page smoke tests** (`src/smoke/`): every route in English and Nepali (44 tests), rendered with API responses recorded from the demo backend (`api-fixtures.json`, no tokens). echarts is a stub there, because jsdom has no canvas.
- **Browser run** (`e2e/`, Playwright 1.66 in Docker):
  - **Stack:** compose project `ams-e2e` with Postgres 18, Redis, the backend (migrate, seed_demo) and the web app's development server, as production runs it today. Nothing is published on the host. A production build would hide errors, because `App.tsx` silences `console.error` in production.
  - **Coverage:** logs in as a scheme admin and opens 23 pages per language, plus 6 interactive parts per language (dropdown, collapse, modal, date picker, tooltip, react-select).
  - **Clock:** the browser starts at 2025-09-30 09:00 UTC with `page.clock.install`. `setFixedTime` stopped echarts at its first frame, so the charts stayed empty.
  - **Screenshots:** 58 full-page screenshots go to `e2e/screenshots/` (gitignored). **The baseline is what this run produces at the step 0 commit**; anyone can regenerate it. Two runs in a row gave 58 identical screenshots.
- **Check script:** `scripts/check.sh` runs the type check, ESLint, jest, the build and the browser run; `--no-browser` skips the browser run, and `--compare <dir>` diffs the screenshots against a saved baseline. About 2 minutes. Result at step 0:
  - type check: 0 errors;
  - ESLint: 263 warnings, 0 errors;
  - jest: 69 tests, 0 failing (was 1 failing);
  - build: passes (it failed on Linux before);
  - browser run: 52 passed.
- **Known problems, recorded and not fixed** (`e2e/tests/known-problems.ts`, `src/smoke/known-problems.ts`). New errors fail the run; entries that stop occurring are reported.
  - Missing React keys in six places: the sidebar, the tariff card, the cost-visualisation table, the asset table and the use-based tariff form.
  - `<tr>` directly in `<table>` in the maintenance cost chart.
  - An array passed to `StyledSelect`, where its propTypes expect an object.
  - `null` input values in the water test form and in the General Information modal.
  - Both `value` and `defaultValue` on the supply record input.
- **Found on the way, not fixed here:**
  - **The superuser can't log in to the panel.** Web login returns 500 for `contract_super`, because it reads the user's scheme name and a superuser has none. The superuser part of the browser run is skipped with that note.
  - **`FRONTEND_DOMAIN_URL` is missing from `backend/.env.dev`.** Without it, the scheme detail endpoint returns 500 and every page breaks. The e2e stack sets it.
  - **Chromium upgrades the host name `web` to HTTPS,** so the e2e stack calls the backend as `ams-web`.
  - **The pages load Google Fonts from the internet,** so an offline run renders differently.

### Step 1: build chain (React stays 17)

- **Create React App 4 → Vite 8:**
  - Move `public/index.html` to the project root and drop `%PUBLIC_URL%`.
  - Keep the `.env` variable names with `envPrefix: 'REACT_APP_'`, read through `import.meta.env` (2 places).
  - Map the `src` base path for imports with `vite-tsconfig-paths`.
  - The `start`/`build`/`test` scripts become `vite`, `vite build` and `vitest`.
- **node-sass → sass 1.109:**
  - Replace `~bootstrap/...` and `~react-toastify/...` with plain package paths.
  - Silence Sass's `@import` deprecation warnings for dependencies (`quietDeps`) until Bootstrap moves to `@use`.
- **Jest → Vitest 5 with jsdom:** the phase 7 tests and the step 0 smoke tests move over, with `jest.fn` becoming `vi.fn`. Testing Library stays at the last versions for React 17 (@testing-library/react 12).
- **ESLint 10:**
  - A flat config with typescript-eslint 8 and eslint-plugin-react-hooks 7, close to the old `react-app` rules.
  - The warning count will change; the bar is no errors and no new warnings in changed code.
- **TypeScript 6.0:**
  - `tsconfig.json` gets `target: ES2022`, `moduleResolution: bundler`, `jsx: react-jsx`, `types: ["vite/client"]`, and `paths` instead of `baseUrl`.
  - Fix the type errors that the newer compiler finds.
- **Node 26 LTS and the production layout:**
  - A multi-stage Dockerfile: build with `node:26-alpine`, then copy `dist/` into an `nginx` image with the configuration from *Production layout*.
  - Rework `docker-compose.yml` into the three networks, publish only 80 and 443 on nginx, and move the development extras to `compose.dev.yml`.
  - The web app calls the relative `/api/v1/`; Django gets the proxy-related settings.
  - This part doesn't depend on React and can ship before the rest of step 1 if needed. It then serves the Create React App build until Vite replaces it.
- **Dependencies:**
  - Remove `react-scripts`, `env-cmd`, `chalk`, `progress-bar-webpack-plugin`, `webpack-bundle-analyzer`, `web-vitals` and `hoist-non-react-statics`.
  - Lift the react-leaflet 3.1.0 / core 1.0.2 pin to the last 3.x, because Vite parses the newer code.
  - Keep the @types/leaflet 1.9.13 pin only if TypeScript 6 still needs it.

**Done when:**
- the check script passes and the screenshots match the baseline;
- the nginx image serves the app, and reloading a deep link such as `/auth/taps` works;
- the Android app works against `http://<host>/api/v1/` through nginx;
- from another machine, only ports 80 and 443 answer (checked with a port scan);
- from inside the nginx container, `db:5432` and `redis:6379` can't be reached.

**Built** (branch `feature/react-upgrade-step1`):
- **Versions:**
  - **Build and tests:** vite 8.4.6 with @vitejs/plugin-react 6.4.0, sass 1.109.0, vitest 5.1.2 with jsdom 31.3.0.
  - **Language and linting:** typescript 6.0.3, eslint 10.17.0, typescript-eslint 8.79.0, eslint-plugin-react-hooks 7.1.1.
  - **Testing Library:** @testing-library/react 12.1.5, jest-dom 8.0.0.
  - **Leaflet:** react-leaflet 3.2.5 with core 1.1.1; @types/leaflet unpinned (^1.9.23).
  - **Runtime:** Node 26 and nginx 1.30.9.
  - The packages listed for removal are gone.
  - The lockfile moved to npm's v3 format.
  - An `overrides` entry lets react-datepicker 3.3.0, which declares React 16, install. Step 4 replaces it.
- **Differences from the plan:**
  - **No vite-tsconfig-paths:** Vite 8 resolves tsconfig `paths` itself (`resolve.tsconfigPaths`).
  - **No eslint-plugin-react, jsx-a11y or import:** they don't support ESLint 10 yet.
    - The other react-app rules are restated in `eslint.config.mjs`.
    - That is why the warnings dropped from 263 to 252.
  - **No `"type": "module"` in package.json:** with it, Vite gives default imports of CommonJS packages the whole `module.exports`, so `react-to-print` broke. The config files are `.mts`/`.mjs` instead.
  - **Shim for simple-react-lightbox:** it reads `process.env`, which Vite doesn't provide, so `src/shims/process-browser.ts` supplies it. It goes when the library is replaced in step 4.
  - **The echarts theme `wonderland.js`** is now an ES module.
  - **One Vitest project per page for the smoke tests:** React logs each warning once per process, so the 44 pages each run in their own process. The 62 page/problem pairs are the same as under Jest.
- **The app calls the relative `/api/v1/`.**
  - The Vite dev server forwards Django's paths to `API_PROXY_TARGET`.
  - `.env` keeps only `REACT_APP_SITE_TITLE`.
  - CORS is no longer needed: `CORS_ALLOWED_ORIGINS` is empty by default.
- **Production layout:**
  - **nginx image:** `frontend/react-project/Dockerfile`, a multi-stage build with its configuration in `frontend/react-project/nginx/`.
  - **`docker-compose.yml`:** the `edge`, `app` and `data` networks. `celery-beat` is only on `data`, and the test broker and simulator are only on `app`.
  - **`compose.dev.yml` (new):** runserver with the source mounted, the Vite dev server, and every port on 127.0.0.1.
  - **Certificate:** nginx uses the one in `NGINX_CERT_DIR` (default `./nginx-certs`, gitignored). Without one it makes a self-signed certificate, which suits tests only.
  - **New Django settings:** `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` and `CORS_ALLOWED_ORIGINS` come from the environment; `SECURE_PROXY_SSL_HEADER` is set; and `SECURE_COOKIES` makes the session and CSRF cookies HTTPS-only. Set `SECURE_COOKIES=True` on the server.
  - **`.env.dev` now sets `FRONTEND_DOMAIN_URL`** (step 0 found it missing).
  - **The `frontend` service is now `nginx`:** in `run_ams.sh`, `tools/pg18_upgrade.sh` and the Postgres plan.
- **Uploaded photos were not persisted before.** `MEDIA_ROOT` was inside the `web` container, so every recreation lost them. They now live in the `media_ams` volume. **Before switching a server, copy them out of the old container:**

  ```
  docker cp <old web container>:/asset-management-tool/media ./media-backup
  ```

  Then copy them into the volume (for example with `docker compose cp`).
- **Static files:** `web` runs `collectstatic` at start into `static_ams`, and nginx serves that volume.
- **Checked:**
  - **`scripts/check.sh --compare e2e/baseline-step0`:**
    - type check: 0 errors;
    - ESLint: 0 errors, 252 warnings;
    - Vitest: 69 tests passing;
    - build: passes;
    - browser run: 52 passed, known problems 10 of 10, and 58 of 58 screenshots the same as the step 0 baseline.
  - **The browser run through the nginx production image**, on a throwaway stack with `DEBUG=False`: 52 passed and 58 of 58 screenshots the same.
    - Known problems aren't seen there, because the production build silences `console.error`.
    - Two harness fixes made this run possible: the session preset now also works on `https:`, and the react-select step finds the dropdown by element id, not by development-only class names.
  - **On the same stack, with curl:**
    - Port 80 redirects to HTTPS, except `/api/` and `/media/`.
    - The Android login (`mobile-login/`) and the health endpoint work over HTTP.
    - The admin and `/main-config/` pages load with their static files.
    - The `/main-config/` session login works through the proxy (CSRF passes, and a foreign Origin gets 403).
    - Uploaded photos are served over HTTP and HTTPS.
    - Index caching is right: `no-cache` for `index.html`, `immutable` for `/assets/`.
  - **Isolation, on the same stack:**
    - from nginx, `db:5432` and `redis:6379` can't be reached, but `web:8000` can;
    - from db, the internet can't be reached;
    - only nginx has published ports.
  - **`compose.dev.yml`:** Vite on 5173 forwards the API and `/main-config/`; Django answers on 8000.
- **Deep links:** the app uses a HashRouter (`/#/auth/taps`), so the server only ever sees `/`. nginx still returns `index.html` for unknown paths.
- **Not checked yet (needs the test server):**
  - the port scan from another machine (here only the compose configuration and `docker ps` were checked);
  - the real Android app against nginx (only its requests were replayed with curl);
  - a real certificate.
- **Found on the way, not changed:**
  - `SECRET_KEY` is written into `settings.py` in this public repository. Move it to the environment and rotate it.
  - The server's compose file uses `.env.dev` with `DEBUG=True`.
  - On a fresh database, `celery-beat` crashes until the migrations have run; `restart: always` brings it back.

### Step 2: React 18

- **React itself:**
  - react, react-dom and their types go to 18.3. `index.tsx` moves to `createRoot`.
  - Fix the type errors from @types/react 18 (mainly `React.FC` no longer adding `children`; 5 files).
- **Libraries that need React 18:**
  - react-redux 9, redux 5 and redux-thunk 3: thunk becomes a named import, and `createStore` is deprecated, so use `legacy_createStore` for now.
  - @testing-library/react 16.
  - react-leaflet 4.
  - react-i18next 18 with i18next 27: read the changelogs; the `t` calls in 123 files are expected to stay unchanged.
- **Automatic batching:**
  - React 18 batches state updates everywhere. Check forms that read state right after setting it.
  - Run the smoke tests once with `<StrictMode>` switched on to find effects that run twice by mistake. Keep it on if the fixes are small.

**Done when:** the check script passes and the screenshots match.

**Built** (branch `feature/react-upgrade-step2`):
- **Versions:**
  - react and react-dom 18.3.1, @types/react 18.3.33, @types/react-dom 18.3.7;
  - react-redux 9.3.3, redux 5.0.1, redux-thunk 3.1.0; `@types/react-redux` removed, because react-redux has its own types;
  - @testing-library/react 16.3.3, with @testing-library/dom 10.4.2 as a direct dependency;
  - react-leaflet 4.2.1 with core 2.1.0;
  - react-i18next 18.0.5 with i18next 27.2.17;
  - formik 2.2.9 → 2.4.9, the version the table already assumed. Within `^2`, it fixes the `<Form>` types under @types/react 18.
- **`overrides`:** react-select, simple-react-lightbox and react-router 5's mini-create-react-context now also accept React 18. They are replaced in steps 3–5.
- **Code:**
  - `index.tsx` uses `createRoot`.
  - The store uses `legacy_createStore` and the named `thunk`, and exports `AppDispatch`. The 7 components that dispatch thunks through `useDispatch` use `useDispatch<AppDispatch>()`. `connect()` is unchanged.
  - `React.SFC` became `React.FC`, and ErrorBoundary got a `children` prop; the plan expected about 5 of those errors, but only 1 appeared.
  - i18next's `whitelist` became `supportedLngs`; it was already an alias. The `t` calls in 114 files compile unchanged.
- **Found by the tests:** under React 18, `/auth/home` without a session ended on `/` instead of the login page.
  - The Dashboard effect depended on `window.location.hash`. react-redux 9 renders synchronously, so the effect ran again for `/login` while Dashboard was still mounted.
  - It now depends on the router's location.
- **Automatic batching:** every setState call site was checked; none depends on state or the DOM updating between two state changes.
- **StrictMode is on** (`index.tsx` and the smoke-test render).
  - It found no effect that misbehaves when run twice.
  - It adds one library warning: react-helmet's `UNSAFE_componentWillMount`, which goes in step 4.
- **Known problems: 5 new entries.** All are React 18.3 deprecation warnings about existing library code, not new defects:
  - defaultProps on function components in reactstrap (step 5), simple-react-lightbox (step 4) and the app's own `StyledSelect`/`CreatableSelect` (must go by step 6);
  - react-helmet's unsafe lifecycle (step 4);
  - findDOMNode in reactstrap's Collapse and Fade, which React 18.3 reports even without StrictMode (step 5).
- **Checked:**
  - `check.sh --compare e2e/baseline-step0`:
    - type check: 0 errors;
    - ESLint: 0 errors, 252 warnings;
    - Vitest: 69 tests passing;
    - build: passes;
    - browser run: 52 passed, 15 of 15 known problems, and 58 of 58 screenshots the same as step 0.
  - The browser run against a production build (`vite preview`): 52 passed and 58 of 58 the same.
  - The nginx image builds and its configuration passes `nginx -t`.
- **For later steps:**
  - **react-toastify 6 (step 4):** `toast.configure()` mounts its container with the old `ReactDOM.render` on the first toast. That logs a React 18 warning and runs toasts in a separate legacy root. Toasts still show. Render `<ToastContainer>` in the app when react-toastify is upgraded.
  - **react-redux 9 development warning:** "Selector unknown returned a different result" on every page, from `App.tsx`'s `useSelector`, which returns a new object. It was left as is, because the login flow relies on App re-rendering on every store change.
  - **Unused import:** `Finance/CashBook/index.tsx` imports `act` from `react-dom/test-utils` without using it, so test code ends up in the bundle. Remove it.

### Step 3: React Router 5 → 7

- **Route config:**
  - Rewrite `routes.ts` and the router setup with `<BrowserRouter>` and `<Routes>`.
  - `PrivateRoute` becomes a layout route that checks the login and renders `<Outlet>`.
  - Route parameters then reach the pages, so the Taps detail can move to `/auth/taps/:deviceId`. Keep `?device=` working as a redirect.
- **Code changes in the 18 files:**
  - `Switch` → `Routes`, `Redirect` → `Navigate`, `component=` → `element=`, and drop `exact`.
  - `useHistory` → `useNavigate`.
  - `withRouter` and `RouteComponentProps` → hooks, or a small `withRouter` helper for the class components.
- **URLs:** every URL stays the same, so bookmarks and the links in notifications keep working. The smoke run visits each one.

**Done when:** the check script passes and every old URL still opens the same page.

**Built** (branch `feature/react-upgrade-step3`):
- **Versions:**
  - react-router 7.18.8. In v7, react-router-dom is only a re-export of react-router, so the app imports react-router directly.
  - Removed: react-router-dom 5, @types/react-router-dom, and the `mini-create-react-context` override.
  - The `history` package is gone with them.
- **HashRouter, not `<BrowserRouter>`:**
  - The app has always used a HashRouter, so every address is `/#/...`.
  - Router 7 still has HashRouter. Keeping it keeps every URL the same; a move to real paths would be a separate change.
- **Route config:**
  - `routes.ts` keeps its shape. Dashboard is a layout route without a path, and its children are the pages.
  - The not-found page is `*`, and the tap page is `/auth/taps/:deviceId?`.
  - `routes/AppRoutes.tsx` turns this into `<Routes>`. Every page keeps its own error boundary.
  - `PrivateRoute` is now the layout route around the "authorized" pages: without a session it renders `<Navigate to="/login">`. Those pages no longer mount, or call the API, before the redirect.
  - Dashboard renders `<Outlet>` in a `Suspense`.
  - The unused template page `core/Protected/Boundary` (it used the old PrivateRoute) was deleted.
- **Behaviour kept as it was with Router 5:**
  - Without a session, `/` and unknown addresses show the not-found page inside the menu.
  - With a session, `/login` shows the not-found page, because the login route is left out.
  - The old `redirectPath` props were never reached (the catch-all came first), so they were dropped.
  - Sub-paths such as `/auth/home/x` now show the not-found page. Router 5 matched prefixes, but nothing links to such addresses.
- **Tap details:**
  - They moved to `/auth/taps/<id>`.
  - `/auth/taps?device=<id>` redirects there (replace, so the back button skips it).
  - The browser run's `auth-taps-detail` page uses the new address, and a new test opens the old one.
- **Other code changes:**
  - `useHistory` → `useNavigate` (Login, Dashboard, Taps).
  - NavLink's `activeClassName` is gone; v7 sets `active` itself.
  - The Dashboard effect reads the router's location instead of `window.location`. Otherwise the login guard's redirect would already be in the address, and the effect sent `/auth/...` without a session on to `/` (the step 2 bug again).
  - The sidebar's group headers were `<Link to="#">`. Router 7 resolves that to `/`, so clicking Finance would have opened the not-found page. They are now `<a href="#">` with `preventDefault`.
- **Tests:**
  - `test-wrapper-render.tsx` uses a HashRouter with a `route` option. Router 7 doesn't take a `history` object.
  - `App.test.tsx` has three new tests: `/` without a session, the old `?device=` address, and `/auth/taps/<id>`.
  - The page smoke tests open `*` as `/`, and leave out optional segments.
- **Checked:** `check.sh --compare e2e/baseline-step0`:
  - type check: 0 errors;
  - ESLint: 0 errors, 248 warnings (4 fewer: unused router imports);
  - Vitest: 72 tests passing, and 13 of 13 smoke known problems;
  - build: passes;
  - browser run: 54 passed (the 52 of step 2 plus the old-address test in both languages), 15 of 15 known problems, and 58 of 58 screenshots the same as step 0.
  - No new known problems.

### Step 4: other libraries (on React 18)

One commit per library, each with its own check-script run:

- **axios 1.x:** fixes security issues; the request and error types change in `api-request.ts`.
- **react-toastify 11:** the CSS import path changes; check the toast options used.
- **react-select 5:** uses emotion and ships its own types, so remove `@types/react-select` and check the custom styles in `StyledSelect` and `CreatableSelect`.
- **react-datepicker 9:** uses date-fns 4. Recheck that picked dates stay UTC days (`getTodayUTC`, `formatDate`), with a test around midnight in a non-UTC browser time zone.
- **react-to-print 3:** `content={() => ref.current}` becomes `contentRef={ref}`.
- **react-helmet → react-helmet-async:** wrap the app in `<HelmetProvider>`.
- **simple-react-lightbox → yet-another-react-lightbox** (4 files).
- **yup 1.x** (31 files): `.nullable()`, `.optional()`, `mixed()` and transforms changed. Add a form test per schema that changes behaviour; the server still validates everything.
- **echarts 6:** check `GeneralChart` and the chart options. Also make `GeneralChart` dispose its chart and follow the window size, which it doesn't do now.

**Done when:** the check script passes and the screenshots match.

**Built** (branch `feature/react-upgrade-step4`, one commit per library):
- **Versions:** axios 1.23, react-toastify 11.2, react-select 5.10, react-datepicker 9.1, react-to-print 3.3, react-helmet-async 3.2, yet-another-react-lightbox 3.33, yup 1.7, echarts 6.1.
  - Removed: react-helmet, simple-react-lightbox, @types/react-select and @types/react-datepicker (both libraries have their own types now).
  - The `overrides` in `package.json` are all gone: every library accepts React 18.
- **axios:** axios 1 also sets `error.code` for HTTP and network errors. `api-request.ts` keeps status 400 for every failed request (only a timeout keeps `ECONNABORTED`), because callers compare the status with 400. New `api-request.test.ts`.
- **react-toastify:**
  - `toast.configure()` is gone; `App` renders `AppToastContainer` (`ToastNotifier.tsx`) with the old settings.
  - The app imports `react-toastify/unstyled`, because v11 would inject its CSS after the app's stylesheet.
  - `ToastNotifier.scss` follows v11's markup. The progress bar is hidden (in v6 it was white on white).
  - New browser test `toasts`: the four kinds of toast. Its screenshot matches a v6 one within 1 pixel.
- **react-select:**
  - `ValueType` → `OnChangeValue`. The app's own props are passed as a spread, because v5's types don't know them.
  - Custom styles in `StyledSelect` and `CreatableSelect`: the placeholder and value are placed absolutely, as in v4 (with `pointer-events: none`), and the input wrapper only loses its margin and padding. Screenshots the same, apart from 1px shifts in two cards.
- **react-datepicker:**
  - v9 sizes the calendar in em, v3 in rem. `EnglishDatepicker.scss` sets v3's sizes again.
  - What still differs: v9's chevron arrows and a 4px shorter header (0.31% of the `ui-datepicker` pixels). That was accepted, and the step 0 baseline screenshot was replaced.
  - New `EnglishDatepicker.test.tsx`: in five time zones at 23:30 UTC, the picker shows the given day, and a picked day reaches `formatDate` as that same day.
- **react-to-print:** `GeneralCard` uses `useReactToPrint({ contentRef })`. The browser run clicks Print and checks that the print frame appears.
- **react-helmet-async:** `<HelmetProvider>` in `index.tsx`, the test wrapper and the page smoke tests. New App test for the page title.
- **Lightbox:**
  - A small `ImageLightbox` component replaces `SRLWrapper`. Linked images and plain `<img>`s inside it are the slides, and a click opens the one clicked. It keeps the `<div>` wrapper, so the pages look the same.
  - Gone with simple-react-lightbox: its providers and the browser `process` shim in `vite.config.mts`.
  - The browser run opens a component picture and closes it with Escape (new screenshot `ui-lightbox`).
- **yup:**
  - Every schema (28 in 25 files) was run on yup 0.32 and on yup 1.7 with the same 56,270 inputs.
  - One schema changed what it accepts: in `QualityTestParameters`, the optional type starts as null, and yup 1's `mixed()` rejects null. It is now `mixed().nullable()`, with a new `schema.test.ts`.
  - After that fix, no schema accepts or rejects anything it didn't before. The other differences are messages on input that was already invalid: null in a required field now gives the form's own "required" message.
  - `oneOf([ref, null])` lost its `null` (yup 1's types reject it; it had no effect).
- **echarts:**
  - echarts 6's new default theme puts legends at the bottom (over the axis labels) and makes bars wider. `wonderland.js` now puts the echarts 5 layout defaults (from `echarts/theme/v5.js`) under the westeros theme, so the charts look as before.
  - `GeneralChart` creates one chart per component, disposes it on unmount, and resizes it with its box (a `ResizeObserver`). The browser run checks that a chart follows a window resize.
  - Options are still applied with `clear()` + `setOption()`. With `notMerge: true`, echarts 6 sometimes left a line chart undrawn, because the pages set their options about 15 times while loading.
- **Known problems:** `helmet-unsafe-lifecycle` and `lightbox-default-props` are gone from both lists.
- **Checked:** `check.sh --compare e2e/baseline-step0` after each library; after the last one:
  - type check: 0 errors;
  - ESLint: 0 errors, 244 warnings (4 fewer: unused imports);
  - Vitest: 100 tests passing (28 new), and 11 of 11 smoke known problems;
  - build: passes;
  - browser run: 55 passed (the new `toasts` test), 13 of 13 known problems, and 61 of 61 screenshots the same as the baseline.
  - The step 0 baseline gained `ui-toasts` and `ui-lightbox`, and `ui-datepicker` was replaced (see above).
- **For step 5:** a success toast and an error toast differ only in colour (green and red). Check them in the colour-blindness pass.

### Step 5: Bootstrap 4 → 5 and reactstrap 8 → 9

- **Why this step is needed:** React 19 needs reactstrap 9, and reactstrap 9 needs Bootstrap 5 (see *What was checked*).
- **Versions:** bootstrap 5.3 and reactstrap 9.2.
- **Classes** (a codemod for the mechanical part, then review):

  | Bootstrap 4 | Bootstrap 5 | Hits (files) |
  |---|---|---|
  | `ml-`/`mr-`/`pl-`/`pr-` | `ms-`/`me-`/`ps-`/`pe-` | 236 (46) |
  | `text-left`/`text-right` | `text-start`/`text-end` | 67 (37) |
  | `form-group` (removed) | `mb-3` | 170 (37) |
  | `custom-select`/`custom-control`/… | `form-select`, `form-check`, `form-switch` | 19 (5) |
  | `sr-only` | `visually-hidden` | 1 |
  | `font-weight-` | `fw-` | 2 |
  | `form-row` | `row g-2` | 2 |

- **SCSS:**
  - The 18 files that use Bootstrap variables and mixins need checking; some are renamed in Bootstrap 5.
  - The custom checkbox and radio styles need redoing for `form-check`.
- **reactstrap 9 API changes** for the components used: Modal, Collapse, Tooltip, Dropdown, Alert, Nav/Tabs and Grid. Read the reactstrap 9 migration notes.
- **Colour-blind check:**
  - Bootstrap's `success` (green) and `danger` (red) colours become more prominent in Bootstrap 5.
  - Wherever the app uses them as the only signal (alerts, buttons, badges), add text or an icon, as the Taps pages do.

**Done when:** the check script passes and the screenshot review finds no broken layouts, missing elements or unreadable text. Small visual differences are accepted (decision 2).

**Built** (branch `feature/react-upgrade-step5`):
- **Versions:** bootstrap 5.3.9 and reactstrap 9.2.3, which brings Popper 2 (`@popperjs/core`, react-popper 2).
- **Bootstrap SCSS** (`frameworks/_cbootstrap.scss`): Bootstrap 5's file order, with the same components as before. Bootstrap 4's custom-forms is part of forms now, and media and print are gone.
- **SCSS changes that keep the look** (found by compiling the app's CSS with Bootstrap 4 and with Bootstrap 5 and comparing them):
  - Bootstrap 5 no longer merges `$theme-colors` and `$colors` with its defaults. Without a fix, `primary`, `danger` and the rest would have disappeared, taking `.btn-primary`, `.text-danger` and so on with them. The app's maps (`$app-theme-colors`, `$app-colors`) are now merged in after Bootstrap's variables.
  - `media-breakpoint-down(x)` means "below x" in Bootstrap 5, but meant "below the next breakpoint" in Bootstrap 4. All 37 calls move one breakpoint up.
  - Bootstrap 4's `hover` and `hover-focus-active` mixins are now in the app's `_mixins.scss`.
  - The app set `$rfs-unit: px`. Bootstrap 4's RFS ignored it; Bootstrap 5's doesn't, so text sizes would have turned into fixed pixels and lost the larger root size at 1366px and wider. The setting is removed.
  - Tables: `$table-accent-bg` now colours every cell (it painted over the blue table headers), so the stripe colour moved to `$table-striped-bg`. `$table-cell-padding` is split into `-y` and `-x`, and cells inherit their colour again (`$table-color: inherit`).
  - Renamed variables: `$enable-rfs`, `$form-check-input-checked-color`, `$form-select-border-radius`, `$form-file-button-*`.
  - Links stay without underline (`$link-decoration: none`). The pagination keeps its line-height.
  - `.form-group` is gone from Bootstrap 5. The app keeps the class with Bootstrap 4's margin, instead of the plan's change to `mb-3`: `mb-3` is 4px more per field, and 28 of the app's rules style things inside `.form-group`.
- **Classes** (a codemod on string literals in `src`, 309 renames in 57 files): `ml`/`mr`/`pl`/`pr` become `ms`/`me`/`ps`/`pe`, `text-left`/`text-right` become `text-start`/`text-end`, `font-weight-bold` becomes `fw-bold`, and `sr-only` becomes `visually-hidden`.
  - Three element ids named `border-left`/`border-right` were left as they were.
  - Most other Bootstrap 4 classes in the plan's table only appeared in the SCSS, or in unused rules. The app's `custom-checkbox` is its own component.
  - The two native `<select>`s are now `form-select`. Bootstrap 5's `.form-control` hides the native arrow.
- **reactstrap 9:** `DropdownMenu right` became `end`. Neither modal uses `ModalHeader`'s close button, so its switch to `btn-close` changes nothing.
- **Known problems:**
  - Gone: `reactstrap-default-props` and `reactstrap-find-dom-node`.
  - New: `reactstrap-tooltip-transition`, a reactstrap 9.2.3 bug. `PopperContent` copies `Fade.defaultProps`, which `Fade`, now a function component, no longer has, and `Tooltip` can't pass a transition. The only effect is that tooltips show without their fade. There is no fixed release; React 19 (step 6) no longer checks propTypes, so the warning goes then.
- **Colour-blind check:**
  - `toast.success`, `toast.error` and `toast.warning` (about 90 calls) differed only in colour. They now show the same tick, cross and warning icons as `SuccessToast` and its siblings.
  - `InfoCard` amounts are green or red, but negative amounts also carry a minus sign.
  - The app doesn't use Bootstrap's `success`/`danger` alerts, buttons or badges.
  - Outside this step's scope: the red lines in the water test and maintenance cost charts.
- **Tests:** the browser run opens the "Add issue log" form in its modal (new screenshot `ui-form`: inputs, an input group, a native select, a checkbox, radios and a file input). Its Bootstrap 4 screenshot was made by running the same test on the step 4 code, and was added to `baseline-step0`.
- **Screenshot review** against `baseline-step0`: 29 of 63 screenshots changed by more than 0.2%. All were reviewed, and none shows a broken layout, a missing element or unreadable text. What changed:
  - 1–2px shifts in tables and rows;
  - buttons a few pixels wider, and a smaller badge on the Taps pages;
  - the user menu 3px higher;
  - in `ui-form`, the native select's chevron, a styled file button and slightly tighter rows;
  - in `ui-toasts`, the new icons.
  - Before the SCSS fixes above, 40 screenshots had changed, several of them badly (table headers unreadable, smaller text everywhere).
- **New baseline:** the step 5 screenshots are saved as `e2e/baseline-step5`, the reference for steps 6 and 7. `baseline-step0` stays as the Bootstrap 4 reference.
- **Checked:** `check.sh --compare e2e/baseline-step5`:
  - type check: 0 errors;
  - ESLint: 0 errors, 244 warnings;
  - Vitest: 100 tests passing, and 11 of 11 smoke known problems;
  - build: passes;
  - browser run: 55 passed, 12 of 12 known problems, and 63 of 63 screenshots the same (a second run, so they are stable).

### Step 6: React 19

- **Versions:** react, react-dom and their types go to 19.3.
- **APIs that React 19 removed or changed:**
  - `propTypes` is ignored, so remove it (2 files).
  - `defaultProps` on function components is ignored, so use default parameters in `StyledSelect` and `CreatableSelect`.
  - The global `JSX` namespace → `React.JSX` (1 place).
  - `useRef()` needs an argument.
  - `ReactDOM.render` was already replaced in step 2, and `findDOMNode` disappears with reactstrap 9 in step 5.
- **react-leaflet 5.**
- **Formik, react-select, react-datepicker and react-toastify:** confirm under React 19 with the smoke tests and the browser run.
- **`<StrictMode>`:** on.
- **Router:** react-router-dom 7 works with React 19; react-router 8 is a later, optional step.

**Done when:** the check script passes, the screenshots match step 5, and a person has clicked through the main pages in English and Nepali (decision 6).

**Built** (branch `feature/react-upgrade-step6`):
- **Versions:** react and react-dom 19.3.1, @types/react 19.3.4, @types/react-dom 19.3.0, react-leaflet 5.0.0 with core 3.0.0. npm couldn't move React and react-leaflet together (its resolver kept the old core), so react-leaflet was removed, React upgraded, and react-leaflet 5 added again.
- **`overrides`:** react-popper 2.3.0, which reactstrap 9 uses for dropdowns and tooltips, accepts React only up to 18 and has had no release since 2022. It uses plain hooks and none of the removed APIs, so it now also accepts React 19.
- **Code:**
  - `StyledSelect` and `CreatableSelect`: the `defaultProps` became default parameters with the same values, and `propTypes` is gone (React 19 ignores both). Their descriptions moved to the `Props` interface. `options` is now optional in the type, as it already was through `defaultProps`; its default is one shared empty array, as before.
  - `JSX.Element` became `React.JSX.Element` (1 place), and `useRef<DatePicker>()` got its `null` argument (1 place).
  - The unused `act` import from `react-dom/test-utils` in `Finance/CashBook/index.tsx` is gone.
  - No other removed API was in use: no string refs, `findDOMNode`, legacy context or `ReactDOM.render`.
- **Found by the browser run: the header's user menu.** Under React 19's StrictMode (development only), react-popper's `Manager` loses the toggle element. It marks itself unmounted in an effect cleanup and never resets that, and React 19 re-attaches refs after StrictMode's simulated remount. Popper then never runs, and the menu opens over its own toggle. The production build is not affected.
  - The fix: the `Dropdown` in `Header.tsx` has `inNavbar`, so Bootstrap's CSS places the menu and Popper isn't used. It is the app's only reactstrap `Dropdown`. Tooltips give Popper their target directly and don't use `Manager`; the tooltip check passes.
  - The menu's screenshot is the same as step 5.
- **Known problems:**
  - Gone: `styled-select-default-props` (fixed), `reactstrap-tooltip-transition` and `quality-results-select-value-array` (both were propTypes warnings, which React 19 no longer gives). The second one's cause is harmless: the quality test result charts pass a list of zero or one option as `value`, which react-select handles.
  - Changed wording: React 19 writes "Check the render method of `Transition`. It was passed a child from Sidebar." for a missing key, and "In HTML, <tr> cannot be a child of <table>" instead of `validateDOMNesting`. In the browser it no longer adds a component stack, so the two null-`value` entries match on their page only.
- **Checked:**
  - `check.sh --compare e2e/baseline-step5`:
    - type check: 0 errors;
    - ESLint: 0 errors, 243 warnings;
    - Vitest: 100 tests passing, and 8 of 8 smoke known problems;
    - build: passes;
    - browser run: 55 passed, 9 of 9 known problems, and 63 of 63 screenshots the same as step 5.
  - The browser run against the production build (`vite preview`): 54 passed, 2 skipped (the toast test needs the dev server; the superuser login is a known backend problem), no console errors, and 62 of 62 screenshots the same as step 5.
  - `baseline-step5` stays the reference for step 7; nothing in step 6 changed the look.
- **Still to do for this step:** the click-through by a person in English and Nepali (decision 6).
- **For step 7:**
  - `@types/react-select` 3.1.2 is still a dev dependency, but react-select 5 has its own types and nothing uses it.
  - The react-popper override and the `inNavbar` workaround can go when reactstrap releases a version without react-popper 2.3 (10.0 is only out as pre-releases).
  - react-router 8 is now possible (it needs React 19.2.7 or later), but optional.

### Step 7: tidy-up

- Remove the last pins and workarounds, e.g. `@types/leaflet` if TypeScript allows a newer one.
- Fix the ESLint warnings in the files touched by steps 1–6.
- Update the README with how to run, test and build the app.

**Done when:** the check script passes with no pins left that lack a comment saying why.

**Built** (branch `feature/react-upgrade-step7`):
- **Packages:**
  - Removed: `@types/react-select` (react-select 5 has its own types), `@testing-library/user-event` (not used) and the direct `@react-leaflet/core` (react-leaflet 5 brings it, and the separate entry caused step 6's npm resolver trouble).
  - Updated within their ranges: classnames 2.5.1 and react-i18next 18.0.6.
  - `@types/leaflet` is at its latest version (1.9.23), so it's no longer held back.
  - `npm outdated` now lists only react-router (8 is optional), Sass and TypeScript.
- **Pins and workarounds that stay,** each with its reason in the web app's `README.md` ("Pinned versions and workarounds"):
  - TypeScript `~6.0`, because typescript-eslint 8.79 supports TypeScript up to 6.0.
  - Sass 1.x: Sass 2.3 still can't compile Bootstrap 5.3.9's own SCSS (checked again). The Sass warnings silenced in `vite.config.mts` stay with it.
  - The react-popper override and the header menu's `inNavbar` (step 6), until reactstrap has a release without react-popper 2.3.
  - React Router 7 (decision 3), Redux's `legacy_createStore` (decision 4), and Playwright 1.66.1 in both `e2e/package.json` and `e2e/compose.yml` (now with a comment: the image carries the browsers for that version).
- **ESLint:** 0 warnings in the files that steps 1–6 touched, down from 142, and 99 in the whole app, down from 243. The other 99 are in files the upgrade didn't touch.
  - All 82 unused-variable warnings fixed: unused imports, variables and state removed, including a `basicAuth` object with a leftover OAuth client id and secret that nothing used.
  - 17 forms used `Object.values(...).map()` only to show a toast per server error: now `forEach`. The same in `api-request.ts`'s file upload, where a debug loop logged the whole request once per file; that loop is gone.
  - Hook dependencies: effects call the action creators from `connect()` (all object-form `mapDispatchToProps`, so they don't change) and `dispatch` directly, with those in the dependency lists. No effect runs more often than before, with two deliberate exceptions:
    - the issue and maintenance log form reloads its component list when the language changes, as the other pages do;
    - the log list rebuilds its date column label when the language changes.
  - The cash book pages compute the period's start and end day while rendering, instead of copying them into state in an effect that ran after every render (and logged them). The three forms that copied `initialData` now use functional state updates.
  - `Dashboard.tsx` keeps its dependency list on purpose (step 2) and now says why; listing `getSchemeDetails`, a new function on every render, would run it after every render.
  - Also changed, though not touched by steps 1–6: the public cash book tables, the same dependency change as the configuration ones.
- **README** (`frontend/react-project/README.md`): what the app is, how to run, test and build it, and the pinned versions.
- **Checked:**
  - `check.sh --compare e2e/baseline-step5`:
    - type check: 0 errors;
    - ESLint: 0 errors, 99 warnings;
    - Vitest: 100 tests passing, and 8 of 8 smoke known problems;
    - build: passes;
    - browser run: 55 passed, 9 of 9 known problems, and 63 of 63 screenshots the same as step 5.
  - `npm ci` accepts the changed lockfile, which the production image needs.

## Order and size

| Step | Size | Depends on |
|---|---|---|
| 0 Safety net | medium | none |
| 1 Build chain | large | 0 |
| 2 React 18 | medium | 1 |
| 3 React Router 7 | medium | 2 |
| 4 Libraries | medium | 2 |
| 5 Bootstrap 5 | large | 2 (not 4) |
| 6 React 19 | medium | 3, 4, 5 |
| 7 Tidy-up | small | 1–6 |

- Steps 3, 4 and 5 are independent of each other and can run in parallel branches, but merge them one at a time.
- Steps 1 and 5 carry the most risk: step 1 because the whole toolchain changes at once, step 5 because the look changes.

## Risks

- **Nobody sees the screen during automated work.** The Playwright screenshots catch crashes and large layout breaks, not subtle ones. A person still has to click through each release (decision 6).
- **Production layout changes** (decision 1). Closing port 8000 breaks every client that still calls Django directly on that port, including any Android build configured with `:8000`. Check the access logs for requests on 8000 first. Test the whole setup on the test server before switching production. *(Still open: this needs the production server.)*
- **Bootstrap 5 changes the look:** spacing, form controls and focus outlines. Small differences are accepted (decision 2); the screenshot review is there to catch real breakage. *(Handled in step 5: every changed screenshot was reviewed.)*
- **yup 1 can accept or reject different input**, so forms behave differently. The server validates everything, so the risk is confusing messages, not bad data. Add form tests. *(Handled in step 4: every schema was run on both versions; the one that changed was fixed and has a test.)*
- **Date picker and UTC:** react-datepicker 9 and date-fns 4 work in the browser's time zone. Keep the UTC conversion in `date-converter.ts` and test it around midnight. *(Handled in step 4: `EnglishDatepicker.test.tsx` checks five time zones at 23:30 UTC.)*
- **Tooltip:** the reactstrap 9 Tooltip could not be tested in jsdom. Check it in the browser run. *(Handled: the browser run opens a tooltip (`ui-tooltip`), and it works on reactstrap 9 and React 19.)*
- **Unused or half-used code:** 347 files with few tests. Expect pages that were already broken to show up in the step 0 smoke run; fix those or record them before upgrading, so they aren't blamed on the upgrade. *(Handled in step 0: they are recorded as known problems.)*

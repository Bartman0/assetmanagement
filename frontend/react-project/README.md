# Web app (React 19, Vite)

The asset management web app: the public dashboard of a water scheme (`#/scheme/<slug>/...`) and
the configuration pages for its staff (`#/auth/...`). It talks to the Django backend in
`backend/asset-management-tool` through `/api/v1/` on its own origin.

Stack: React 19 with TypeScript 6, Vite 8, Redux 5 with `connect()`, React Router 7 (HashRouter),
Bootstrap 5.3 with reactstrap 9, Formik with yup, i18next (English and Nepali). How it got here:
`docs/plan-react-upgrade.md`.

## Run

Needs Node 26 and npm (one lockfile, `package-lock.json`).

- `npm ci` installs the packages.
- `npm start` runs the Vite development server on http://localhost:5173. It forwards `/api`,
  `/media`, `/static`, `/admin`, `/main-config` and `/help` to the backend at `API_PROXY_TARGET`
  (default `http://localhost:8000`). See `vite.config.mts`.
- Or run everything in Docker, the backend included, with hot reload:
  `docker compose -f docker-compose.yml -f compose.dev.yml up -d` in the repository root (see the
  root `README.md`).

In development, React's StrictMode is on (`src/index.tsx`): it renders twice and runs effects
twice, to find effects that don't clean up after themselves.

## Test

- `npx vitest run` runs the unit tests and the page smoke tests. The smoke tests render every page
  in English and Nepali against recorded API answers (`src/smoke/api-fixtures.json`) and fail on
  any console error that isn't in `src/smoke/known-problems.ts`.
- `npm run typecheck` and `npm run lint` run the type check and ESLint.
- `scripts/check.sh` runs all of it in Docker, and then the browser smoke run: Playwright against a
  throwaway backend with demo data, with a screenshot of every page and of the main interactive
  parts in `e2e/screenshots/`. Its known problems are in `e2e/tests/known-problems.ts`.
  - `scripts/check.sh --compare e2e/baseline-step5` also compares the screenshots with a saved set
    and writes a report to `e2e/screenshot-report/`. The baselines are not in git; save one by
    copying `e2e/screenshots/` after a run that you have checked.
  - The script needs the Docker volume `ams-react-nm-26` with the app's `node_modules`, and prints
    the command to create it when it's missing. Refresh it after a change to `package-lock.json`.
  - See the header of `scripts/check.sh` for the other options.

## Build

- `npm run build` writes the production build to `dist/`, and `npm run preview` serves it. The app
  calls the API on its own origin (`/api/v1/`), so the build has no backend address in it, and one
  build works for every environment.
- The `Dockerfile` builds the production image: the app served by nginx, which also forwards the
  API and Django's pages to the backend (configuration in `nginx/`). The root
  `docker-compose.yml` runs it.

## Pinned versions and workarounds

Each of these holds something back on purpose. Check the reason before you remove one.

- **TypeScript `~6.0`**, not 7: typescript-eslint 8.79 supports TypeScript up to 6.0
  (`>=4.8.4 <6.1.0`).
- **Sass `^1`**, not 2: Sass 2.3 can't compile Bootstrap 5.3.9's own SCSS ("Undefined operation"
  in Bootstrap's `divide()`). Checked on 2027-01-01.
  - Sass 1 warns about `@import`, `/` for division and the global colour functions at every use,
    in Bootstrap's SCSS and in the app's. `vite.config.mts` silences those warnings until
    Bootstrap moves to `@use`, which is planned for Bootstrap 6.
- **`overrides` for react-popper:** reactstrap 9.2.3 uses react-popper 2.3.0 for dropdowns and
  tooltips. react-popper 2.3.0 declares React up to 18 and hasn't had a release since 2022, but
  works with React 19. The override lets it accept React 19.
  - react-popper loses the dropdown toggle under React 19's StrictMode, in development only, and
    the menu then covers its toggle. The header's user menu (`Dashboard/Header/Header.tsx`) has
    `inNavbar`, so Bootstrap's CSS places it, not react-popper.
  - Both can go when reactstrap releases a version without react-popper 2.3; reactstrap 10 is only
    out as pre-releases.
- **React Router `^7`**, not 8: react-router 8 is possible now, but it's a separate, optional
  step (plan, decision 3).
- **Redux `legacy_createStore`:** Redux 5 marks `createStore` as deprecated in favour of Redux
  Toolkit. The app keeps its own store pattern (plan, decision 4).
- **Playwright 1.66.1** in `e2e/package.json` and `e2e/compose.yml`: the npm package and the
  Docker image must be the same version, because the image carries the browsers for that version.

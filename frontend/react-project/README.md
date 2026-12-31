# Web app (React 17, Vite)

Needs Node 26 and npm (one lockfile, `package-lock.json`).

- `npm ci` installs the packages.
- `npm start` runs the Vite development server on port 5173. It forwards `/api`, `/media`, `/static`, `/admin`, `/main-config` and `/help` to the backend at `API_PROXY_TARGET` (default `http://localhost:8000`). See `vite.config.mts`.
- `npm run build` writes the production build to `dist/`. The app calls the API on its own origin (`/api/v1/`), so the build has no backend address in it.
- `npx vitest run` runs the unit tests and the page smoke tests.
- `scripts/check.sh` runs every check in Docker: type check, ESLint, tests, build and the browser smoke run with screenshots (see the script's header).

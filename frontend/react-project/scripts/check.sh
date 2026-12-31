#!/usr/bin/env bash
# One check for the web app (docs/plan-react-upgrade.md, step 0), all in Docker:
#   1. type check (tsc)            fails on any type error
#   2. ESLint                      counts warnings; fails on errors
#   3. jest tests                  unit tests and the page smoke tests (src/smoke)
#   4. production build            on Linux's case-sensitive file system
#   5. browser smoke run           Playwright against a throwaway backend with demo data,
#                                  screenshots in e2e/screenshots/
#
# Usage: frontend/react-project/scripts/check.sh [options]
#   --no-browser       skip the browser smoke run (steps 1-4 only)
#   --compare DIR      after the browser run, compare its screenshots with the baseline in DIR
#                      (a saved copy of e2e/screenshots); report in e2e/screenshot-report/
#   --keep-stack       leave the e2e backend and frontend running afterwards (faster reruns;
#                      stop with: docker compose -p ams-e2e -f e2e/compose.yml down -v --rmi local)
#   --record-api       record the API responses during the browser run and rewrite the jest
#                      fixtures src/smoke/api-fixtures.json from them
#
# Steps 1-4 run in node:14 with the app's node_modules from the Docker volume ams-react-nm
# (mounted at /work/node_modules), on a copy of the working tree. Exit code 0 only when every
# step passed. Logs: .check/ (gitignored).
set -uo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
E2E_DIR="$APP_DIR/e2e"
OUT_DIR="$APP_DIR/.check"
NODE_IMAGE="node:14"
NM_VOLUME="ams-react-nm"
COMPOSE=(docker compose -p ams-e2e -f "$E2E_DIR/compose.yml")

browser=1
compare_dir=""
keep_stack=0
record_api=0
while [ $# -gt 0 ]; do
    case "$1" in
        --no-browser) browser=0 ;;
        --compare) compare_dir="${2:-}"; shift ;;
        --keep-stack) keep_stack=1 ;;
        --record-api) record_api=1 ;;
        -h|--help) sed -n '2,24p' "$0"; exit 0 ;;
        *) echo "Unknown option: $1 (see --help)" >&2; exit 2 ;;
    esac
    shift
done
if [ -n "$compare_dir" ]; then
    if [ "$browser" = 0 ]; then echo "--compare needs the browser run" >&2; exit 2; fi
    compare_dir="$(cd "$compare_dir" 2>/dev/null && pwd)" || { echo "Baseline folder not found" >&2; exit 2; }
fi

# Blue for passed, orange for failed, always with the words (colour-blind safe); only on a terminal.
if [ -t 1 ]; then BLUE=$'\e[38;5;32m'; ORANGE=$'\e[38;5;208m'; BOLD=$'\e[1m'; RESET=$'\e[0m'; else BLUE=""; ORANGE=""; BOLD=""; RESET=""; fi
summary=()
failed=0
record() { # name, ok(0/1), detail
    if [ "$2" = 0 ]; then summary+=("${BLUE}passed${RESET}  $(printf '%-14s' "$1") $3")
    else summary+=("${ORANGE}FAILED${RESET}  $(printf '%-14s' "$1") $3"); failed=1; fi
}
started=$(date +%s)

docker volume inspect "$NM_VOLUME" >/dev/null 2>&1 || {
    echo "Docker volume $NM_VOLUME (the app's node_modules) is missing. Create it with:" >&2
    echo "  docker volume create $NM_VOLUME && docker run --rm -v \"$APP_DIR\":/src:ro -v $NM_VOLUME:/work/node_modules -w /work $NODE_IMAGE sh -c 'cp /src/package*.json . && npm ci'" >&2
    exit 2
}

rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR"

# ---------- 1-4: static checks, tests and build in node:14 ----------
echo "${BOLD}== Type check, ESLint, jest and build (node:14)${RESET}"
t0=$(date +%s)
docker run --rm -e HOST_UID="$(id -u)" -e HOST_GID="$(id -g)" \
    -v "$APP_DIR":/src:ro -v "$NM_VOLUME":/work/node_modules -v "$OUT_DIR":/out -w /work "$NODE_IMAGE" bash -c '
    # A copy on the container file system: case-sensitive like any Linux build server.
    tar -C /src --warning=no-file-changed --exclude=./node_modules --exclude=./build --exclude=./e2e --exclude=./.check -cf - . | tar -C /work -xf -

    echo "-- tsc"
    npx tsc --noEmit -p . > /out/tsc.txt 2>&1; echo "TSC_EXIT=$?" >> /out/results.env
    echo "TSC_ERRORS=$(grep -c "error TS" /out/tsc.txt)" >> /out/results.env

    echo "-- eslint"
    npx eslint --ext .js,.jsx,.ts,.tsx src -f json -o /out/eslint.json > /out/eslint.txt 2>&1; echo "ESLINT_EXIT=$?" >> /out/results.env
    node -e "const r=require(\"/out/eslint.json\");let w=0,e=0;r.forEach(f=>{w+=f.warningCount;e+=f.errorCount});console.log(\"ESLINT_WARNINGS=\"+w+\"\nESLINT_ERRORS=\"+e)" >> /out/results.env 2>/dev/null \
        || echo "ESLINT_WARNINGS=?" >> /out/results.env

    echo "-- jest"
    CI=true npx react-scripts test --watchAll=false --json --outputFile=/out/jest.json > /out/jest.txt 2>&1; echo "JEST_EXIT=$?" >> /out/results.env
    node -e "const r=require(\"/out/jest.json\");console.log(\"JEST_SUITES=\"+r.numTotalTestSuites+\"\nJEST_TESTS=\"+r.numTotalTests+\"\nJEST_FAILED=\"+r.numFailedTests+\"\nJEST_FAILED_SUITES=\"+r.numFailedTestSuites)" >> /out/results.env 2>/dev/null \
        || echo "JEST_TESTS=?" >> /out/results.env

    echo "-- build"
    # Not CI=true: react-scripts build would then treat the ESLint warnings as errors.
    npm run build > /out/build.txt 2>&1; echo "BUILD_EXIT=$?" >> /out/results.env
    chown -R "$HOST_UID:$HOST_GID" /out
'
static_seconds=$(( $(date +%s) - t0 ))
# shellcheck disable=SC1091
. "$OUT_DIR/results.env" 2>/dev/null || true

record "type check" "$([ "${TSC_EXIT:-1}" = 0 ] && echo 0 || echo 1)" "${TSC_ERRORS:-?} type errors (log .check/tsc.txt)"
record "ESLint" "$([ "${ESLINT_ERRORS:-1}" = 0 ] && [ "${ESLINT_WARNINGS:-?}" != "?" ] && echo 0 || echo 1)" \
    "${ESLINT_WARNINGS:-?} warnings, ${ESLINT_ERRORS:-?} errors (.check/eslint.json)"
record "jest" "$([ "${JEST_EXIT:-1}" = 0 ] && echo 0 || echo 1)" \
    "${JEST_SUITES:-?} suites, ${JEST_TESTS:-?} tests, ${JEST_FAILED:-?} failed (.check/jest.txt)"
record "build" "$([ "${BUILD_EXIT:-1}" = 0 ] && echo 0 || echo 1)" "react-scripts build (.check/build.txt)"
echo "   (${static_seconds}s)"

# ---------- 5: browser smoke run ----------
if [ "$browser" = 1 ]; then
    echo "${BOLD}== Browser smoke run (Playwright, compose project ams-e2e)${RESET}"
    t0=$(date +%s)
    cleanup_stack() {
        if [ "$keep_stack" = 0 ]; then
            "${COMPOSE[@]}" --profile run down -v --rmi local --remove-orphans >/dev/null 2>&1
        fi
    }
    trap cleanup_stack EXIT
    # Fresh database every run: seed_demo only fills an empty one.
    "${COMPOSE[@]}" --profile run down -v --remove-orphans >/dev/null 2>&1
    mkdir -p "$E2E_DIR/screenshots" "$E2E_DIR/test-results" "$E2E_DIR/screenshot-report"
    if "${COMPOSE[@]}" up -d --build --wait --wait-timeout 600 db redis web frontend > "$OUT_DIR/e2e-up.txt" 2>&1; then
        export E2E_UID E2E_GID
        E2E_UID="$(id -u)"; E2E_GID="$(id -g)"
        run_env=(-e "E2E_WORKERS=${E2E_WORKERS:-3}")
        [ "$record_api" = 1 ] && run_env+=(-e RECORD_API=1)
        if [ -n "$compare_dir" ]; then
            export E2E_BASELINE="$compare_dir"
            run_env+=(-e COMPARE=1)
        fi
        [ "$record_api" = 1 ] && rm -rf "$E2E_DIR/test-results/api"
        "${COMPOSE[@]}" run --rm -T "${run_env[@]}" playwright bash /e2e-src/run-in-container.sh 2>&1 \
            | grep -v '^ Container ' | tee "$OUT_DIR/e2e.txt"
        e2e_exit=${PIPESTATUS[0]}
        "${COMPOSE[@]}" logs --no-color web frontend > "$OUT_DIR/e2e-services.txt" 2>&1
        passed=$(grep -Eo '[0-9]+ passed' "$OUT_DIR/e2e.txt" | tail -1)
        failedn=$(grep -Eo '[0-9]+ failed' "$OUT_DIR/e2e.txt" | tail -1)
        shots=$(find "$E2E_DIR/screenshots" -name '*.png' | wc -l | tr -d ' ')
        record "browser run" "$e2e_exit" "${passed:-0 passed}${failedn:+, $failedn}; $shots screenshots in e2e/screenshots/ (.check/e2e.txt)"
        if [ -f "$E2E_DIR/test-results/console-summary.txt" ]; then
            known=$(head -1 "$E2E_DIR/test-results/console-summary.txt")
            summary+=("        $(printf '%-14s' "") $known (e2e/test-results/console-summary.txt)")
        fi
        if [ -n "$compare_dir" ] && [ -f "$E2E_DIR/screenshot-report/report.txt" ]; then
            summary+=("        $(printf '%-14s' "") $(sed -n 2p "$E2E_DIR/screenshot-report/report.txt" | sed 's/^ *//') (e2e/screenshot-report/index.html)")
        fi
        if [ "$record_api" = 1 ] && [ "$e2e_exit" = 0 ]; then
            if docker run --rm -v "$APP_DIR":/app -w /app/e2e --user "$(id -u):$(id -g)" "$NODE_IMAGE" \
                node make-jest-fixtures.mjs > "$OUT_DIR/fixtures.txt" 2>&1; then
                record "API fixtures" 0 "$(tail -1 "$OUT_DIR/fixtures.txt" | sed "s#$APP_DIR/##; s#/app/##")"
            else
                record "API fixtures" 1 "make-jest-fixtures.mjs failed (.check/fixtures.txt)"
            fi
        fi
    else
        cat "$OUT_DIR/e2e-up.txt"
        "${COMPOSE[@]}" logs --no-color > "$OUT_DIR/e2e-services.txt" 2>&1
        record "browser run" 1 "the e2e stack did not start (.check/e2e-up.txt, .check/e2e-services.txt)"
    fi
    echo "   ($(( $(date +%s) - t0 ))s)"
else
    summary+=("skipped  browser run     (--no-browser)")
fi

echo
echo "${BOLD}== Summary ($(( $(date +%s) - started ))s)${RESET}"
printf '%s\n' "${summary[@]}"
if [ "$failed" = 0 ]; then echo "${BLUE}${BOLD}All checks passed.${RESET}"; else echo "${ORANGE}${BOLD}Some checks FAILED.${RESET}"; fi
exit "$failed"

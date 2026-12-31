#!/usr/bin/env bash
# Runs inside the playwright service of compose.yml (started by ../scripts/check.sh):
# copies the e2e sources into the container, installs them, runs the smoke run and, when a
# baseline is mounted at /baseline with COMPARE=1, compares the screenshots with it.
set -uo pipefail

cd /e2e
tar -C /e2e-src --warning=no-file-changed --exclude=./node_modules --exclude=./screenshots --exclude=./test-results \
    --exclude=./screenshot-report --exclude='./baseline*' -cf - . | tar -xf -
npm ci --no-audit --no-fund --loglevel=error >/tmp/npm-ci.log 2>&1 || { cat /tmp/npm-ci.log; exit 2; }

npx playwright test "$@"
status=$?

if [ "${COMPARE:-0}" = "1" ]; then
    node compare.mjs /baseline screenshots screenshot-report || status=1
fi
exit $status

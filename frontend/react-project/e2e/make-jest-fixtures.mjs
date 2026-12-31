// Turns the API responses recorded by a browser run with RECORD_API=1 (test-results/api/)
// into the fixtures of the Vitest page smoke tests (../src/smoke/api-fixtures.json). The file
// name dates from Jest.
//
//   node make-jest-fixtures.mjs [recording dir] [output file]
//
// Only GET requests are kept, keyed as src/smoke/api-mock.ts looks them up:
// "GET <path without leading slash>?<sorted query>".
import fs from 'node:fs';
import path from 'node:path';

const here = path.dirname(new URL(import.meta.url).pathname);
const recordDir = process.argv[2] || path.join(here, 'test-results', 'api');
const outFile = process.argv[3] || path.join(here, '..', 'src', 'smoke', 'api-fixtures.json');

function key(method, url) {
    const parsed = new URL(url.replace(/^\/+/, ''), 'http://api.invalid/');
    parsed.searchParams.sort();
    const query = parsed.searchParams.toString();
    return `${method} ${parsed.pathname.replace(/^\//, '')}${query ? `?${query}` : ''}`;
}

const fixtures = {};
for (const file of fs.readdirSync(recordDir).sort()) {
    const { method, url, status, body } = JSON.parse(fs.readFileSync(path.join(recordDir, file), 'utf8'));
    if (method !== 'GET') continue;
    fixtures[key(method, url)] = { status, body };
}
const sorted = Object.fromEntries(Object.keys(fixtures).sort().map((k) => [k, fixtures[k]]));
fs.writeFileSync(outFile, JSON.stringify(sorted, null, 2) + '\n');
console.log(`${Object.keys(sorted).length} fixtures written to ${outFile}`);

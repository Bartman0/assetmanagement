import * as fs from 'fs';
import * as path from 'path';
import { CONSOLE_DIR, ConsoleProblem, SCREENSHOT_DIR } from './fixtures';
import { KNOWN_PROBLEMS } from './known-problems';

// Writes test-results/console-summary.txt: which known problems were seen where, which entries
// of known-problems.ts matched nothing (fixed? remove them), and the unexpected errors.
export default function globalTeardown() {
    const files = fs.existsSync(CONSOLE_DIR) ? fs.readdirSync(CONSOLE_DIR) : [];
    const seen = new Map<string, Set<string>>();
    const unexpected: string[] = [];
    for (const file of files) {
        const { lang, problems } = JSON.parse(fs.readFileSync(path.join(CONSOLE_DIR, file), 'utf8')) as {
            lang: string;
            problems: ConsoleProblem[];
        };
        for (const p of problems) {
            if (p.known) {
                if (!seen.has(p.known)) seen.set(p.known, new Set());
                seen.get(p.known)!.add(`${lang}/${p.pageId}`);
            } else {
                unexpected.push(`${lang}/${p.pageId} [${p.kind}] ${p.message.split('\n')[0].slice(0, 300)}`);
            }
        }
    }
    const lines: string[] = [];
    lines.push(`Known problems seen: ${seen.size} of ${KNOWN_PROBLEMS.length} entries`);
    for (const problem of KNOWN_PROBLEMS) {
        const where = seen.get(problem.id);
        lines.push(`  ${where ? 'seen    ' : 'NOT SEEN'} ${problem.id}${where ? ` (${where.size}x: ${[...where].sort().join(', ')})` : ''}`);
    }
    lines.push(`Unexpected errors: ${unexpected.length}`);
    for (const u of [...new Set(unexpected)].sort()) lines.push(`  ${u}`);
    const count = (dir: string): number =>
        fs.existsSync(dir)
            ? fs.readdirSync(dir, { withFileTypes: true }).reduce((n, e) => n + (e.isDirectory() ? count(path.join(dir, e.name)) : e.name.endsWith('.png') ? 1 : 0), 0)
            : 0;
    lines.push(`Screenshots: ${count(SCREENSHOT_DIR)}`);
    const text = lines.join('\n') + '\n';
    fs.writeFileSync(path.join(CONSOLE_DIR, '..', 'console-summary.txt'), text);
    console.log('\n' + text);
}

// Compares a run's screenshots with a saved baseline and writes a short report.
//
//   node compare.mjs <baseline dir> <new dir> <report dir>
//
// A screenshot counts as changed when its size differs or more than MAX_DIFF_RATIO of its pixels
// differ (pixelmatch, per-pixel threshold PIXEL_THRESHOLD, anti-aliasing ignored). Writes
// report.txt and index.html (baseline, new and diff side by side) to the report dir.
// Colours: changed pixels orange, unchanged parts dimmed; no red/green (colour-blind safe).
// Exit code 1 when a screenshot changed or is missing; new screenshots are only listed.
import fs from 'node:fs';
import path from 'node:path';
import pixelmatch from 'pixelmatch';
import { PNG } from 'pngjs';

const PIXEL_THRESHOLD = Number(process.env.PIXEL_THRESHOLD || 0.1);
const MAX_DIFF_RATIO = Number(process.env.MAX_DIFF_RATIO || 0.002);
const ORANGE = [230, 159, 0];
const BLUE = [0, 114, 178];

const [baseDir, newDir, reportDir] = process.argv.slice(2);
if (!baseDir || !newDir || !reportDir) {
    console.error('usage: node compare.mjs <baseline dir> <new dir> <report dir>');
    process.exit(2);
}

const listPngs = (dir) =>
    fs.existsSync(dir)
        ? fs.readdirSync(dir, { recursive: true }).filter((f) => f.endsWith('.png')).map((f) => f.split(path.sep).join('/')).sort()
        : [];

const baseline = listPngs(baseDir);
const current = new Set(listPngs(newDir));
if (baseline.length === 0) {
    console.error(`No screenshots in the baseline folder ${baseDir}.`);
    process.exit(2);
}

// Empty the report folder (it may be a mount point, so keep the folder itself).
fs.mkdirSync(reportDir, { recursive: true });
for (const entry of fs.readdirSync(reportDir)) fs.rmSync(path.join(reportDir, entry), { recursive: true, force: true });

const results = [];
for (const name of baseline) {
    if (!current.has(name)) {
        results.push({ name, status: 'missing' });
        continue;
    }
    const a = PNG.sync.read(fs.readFileSync(path.join(baseDir, name)));
    const b = PNG.sync.read(fs.readFileSync(path.join(newDir, name)));
    const width = Math.max(a.width, b.width);
    const height = Math.max(a.height, b.height);
    // Pad both to the same size (white), so a page that grew still gets a useful diff image.
    const pad = (img) => {
        if (img.width === width && img.height === height) return img;
        const out = new PNG({ width, height });
        out.data.fill(255);
        PNG.bitblt(img, out, 0, 0, img.width, img.height, 0, 0);
        return out;
    };
    const diff = new PNG({ width, height });
    const differing = pixelmatch(pad(a).data, pad(b).data, diff.data, width, height, {
        threshold: PIXEL_THRESHOLD,
        includeAA: false,
        alpha: 0.2,
        diffColor: ORANGE,
        diffColorAlt: BLUE,
        aaColor: [200, 200, 200],
    });
    const ratio = differing / (width * height);
    const sizeChanged = a.width !== b.width || a.height !== b.height;
    const changed = sizeChanged || ratio > MAX_DIFF_RATIO;
    const result = { name, status: changed ? 'changed' : 'same', ratio, differing, sizes: sizeChanged ? `${a.width}x${a.height} -> ${b.width}x${b.height}` : '' };
    if (changed) {
        const dir = path.join(reportDir, 'images', name.replace(/\.png$/, ''));
        fs.mkdirSync(dir, { recursive: true });
        fs.copyFileSync(path.join(baseDir, name), path.join(dir, 'baseline.png'));
        fs.copyFileSync(path.join(newDir, name), path.join(dir, 'new.png'));
        fs.writeFileSync(path.join(dir, 'diff.png'), PNG.sync.write(diff));
        result.dir = path.relative(reportDir, dir).split(path.sep).join('/');
    }
    results.push(result);
}
const added = [...current].filter((n) => !baseline.includes(n));

const count = (s) => results.filter((r) => r.status === s).length;
const pct = (r) => `${(r.ratio * 100).toFixed(2)}%`;
const lines = [
    `Screenshot comparison: ${baseline.length} in the baseline, ${current.size} in this run`,
    `  same ${count('same')}, changed ${count('changed')}, missing ${count('missing')}, new ${added.length}`,
    `  (changed: size differs or more than ${(MAX_DIFF_RATIO * 100).toFixed(2)}% of the pixels differ)`,
];
for (const r of results.filter((r) => r.status !== 'same')) {
    lines.push(`  ${r.status.toUpperCase().padEnd(8)} ${r.name}${r.status === 'changed' ? `  ${pct(r)} of the pixels${r.sizes ? `, size ${r.sizes}` : ''}` : ''}`);
}
for (const n of added) lines.push(`  NEW      ${n}`);
const text = lines.join('\n') + '\n';
fs.writeFileSync(path.join(reportDir, 'report.txt'), text);

const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const rows = results
    .filter((r) => r.status !== 'same')
    .map((r) =>
        r.status === 'missing'
            ? `<section><h2><span class="tag changed">missing</span> ${esc(r.name)}</h2><p>In the baseline, not in this run.</p></section>`
            : `<section><h2><span class="tag changed">changed</span> ${esc(r.name)} <small>${pct(r)} of the pixels${r.sizes ? `, size ${esc(r.sizes)}` : ''}</small></h2>
<div class="row"><figure><figcaption>baseline</figcaption><img src="${r.dir}/baseline.png"></figure>
<figure><figcaption>this run</figcaption><img src="${r.dir}/new.png"></figure>
<figure><figcaption>difference (orange)</figcaption><img src="${r.dir}/diff.png"></figure></div></section>`,
    )
    .join('\n');
const same = results.filter((r) => r.status === 'same').map((r) => `<li><span class="tag same">same</span> ${esc(r.name)}</li>`).join('');
const html = `<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Screenshot comparison</title>
<style>
body { font: 14px/1.4 system-ui, sans-serif; margin: 1.5rem; color: #222; }
.tag { display: inline-block; padding: 0 .4em; border-radius: 3px; font-weight: 600; font-size: 12px; text-transform: uppercase; }
.tag.changed { background: rgb(${ORANGE}); color: #000; }
.tag.same { background: rgb(${BLUE}); color: #fff; }
.row { display: flex; gap: 1rem; align-items: flex-start; }
figure { margin: 0; flex: 1; } figure img { width: 100%; border: 1px solid #ccc; }
figcaption { font-weight: 600; margin-bottom: .25rem; }
section { margin-bottom: 2rem; } ul { columns: 3; list-style: none; padding: 0; }
</style></head><body>
<h1>Screenshot comparison</h1>
<pre>${esc(text)}</pre>
${rows || '<p>No changed or missing screenshots.</p>'}
${added.length ? `<h2>New in this run</h2><ul>${added.map((n) => `<li>${esc(n)}</li>`).join('')}</ul>` : ''}
<h2>Same as the baseline</h2><ul>${same}</ul>
</body></html>
`;
fs.writeFileSync(path.join(reportDir, 'index.html'), html);

console.log('\n' + text);
process.exit(count('changed') + count('missing') > 0 ? 1 : 0);

// Vitest global setup of the page smoke tests (vite.config.mts). Every page runs in its own worker
// (pages.smoke.test.tsx) and writes the known problems it saw to SMOKE_RESULTS; at the end of the
// run this prints one summary for all pages, as the single-process Jest run did.
import fs from "fs";
import path from "path";
import { KNOWN_PROBLEMS } from "./known-problems";

export default function setup() {
  const dir = process.env.SMOKE_RESULTS;
  if (!dir) return undefined;
  fs.rmSync(dir, { recursive: true, force: true });

  return () => {
    const files = fs.existsSync(dir) ? fs.readdirSync(dir) : [];
    if (files.length === 0) return;
    const seen = new Set<string>();
    const unmatched = new Set<string>();
    files.forEach((file) => {
      const result = JSON.parse(fs.readFileSync(path.join(dir, file), "utf8"));
      result.seen.forEach((id: string) => seen.add(id));
      result.unmatched.forEach((key: string) => unmatched.add(key));
    });
    fs.rmSync(dir, { recursive: true, force: true });

    const notSeen = KNOWN_PROBLEMS.filter((p) => !seen.has(p.id)).map((p) => p.id);
    const lines = [`Page smoke tests (${files.length} pages): known problems seen: ${seen.size} of ${KNOWN_PROBLEMS.length}.`];
    if (notSeen.length) lines.push(`Not seen (fixed? remove them): ${notSeen.join(", ")}`);
    if (unmatched.size) lines.push(`API calls without a fixture (answered 404): ${[...unmatched].sort().join(", ")}`);
    // eslint-disable-next-line no-console
    console.info(lines.join("\n"));
  };
}

import * as fs from 'fs';
import * as path from 'path';
import { CONSOLE_DIR, SCREENSHOT_DIR } from './fixtures';
import { LANGS } from './pages';

export default function globalSetup() {
    // Only this run's screenshots, so a page that disappears also disappears from the folder.
    // Empty the folder, not the folder itself: it is a mount point in the container.
    fs.mkdirSync(SCREENSHOT_DIR, { recursive: true });
    for (const entry of fs.readdirSync(SCREENSHOT_DIR)) {
        fs.rmSync(path.join(SCREENSHOT_DIR, entry), { recursive: true, force: true });
    }
    for (const lang of LANGS) fs.mkdirSync(path.join(SCREENSHOT_DIR, lang), { recursive: true });
    fs.rmSync(CONSOLE_DIR, { recursive: true, force: true });
}

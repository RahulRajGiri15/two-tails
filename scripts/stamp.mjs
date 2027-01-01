// Writes a release id into web/sw.js, made from every other file in web/.
// Run "node scripts/stamp.mjs" after any change there. A test fails when it was forgotten.
import { createHash } from 'node:crypto';
import { readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';

const WEB = fileURLToPath(new URL('../web', import.meta.url)), SW = join(WEB, 'sw.js');
const TEXT = /\.(html|css|js|json|svg|txt|webmanifest)$/;

export function releaseId() {
  const names = readdirSync(WEB, { recursive: true, withFileTypes: true }).filter((f) => f.isFile())
    .map((f) => relative(WEB, join(f.parentPath, f.name)).replaceAll('\\', '/')).filter((n) => n !== 'sw.js' && !/(^|\/)\./.test(n)).sort();
  const hash = createHash('sha256');
  for (const n of names) {
    const bytes = readFileSync(join(WEB, n));
    // Line ends differ between computers, and that is no change.
    hash.update(n).update(TEXT.test(n) ? bytes.toString('utf8').replaceAll('\r\n', '\n') : bytes);
  }
  return hash.digest('hex').slice(0, 10);
}

export const stamped = () => readFileSync(SW, 'utf8').match(/const RELEASE = '(\w+)'/)[1];

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  writeFileSync(SW, readFileSync(SW, 'utf8').replace(/const RELEASE = '\w+'/, `const RELEASE = '${releaseId()}'`));
  console.log('release', stamped());
}

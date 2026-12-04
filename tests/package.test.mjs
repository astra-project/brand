// The npm package's contract: what it ships, and that every entry point
// resolves. Run with `npm test`; it needs only Node.js and npm.
import assert from 'node:assert/strict';
import { execFile } from 'node:child_process';
import { readdir, readFile, stat } from 'node:fs/promises';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { promisify } from 'node:util';

const root = fileURLToPath(new URL('../', import.meta.url));
const read = (file) => readFile(path.join(root, file), 'utf8');
const manifest = JSON.parse(await read('package.json'));

/** The files in a folder, as package-relative POSIX paths; `recursive` includes subfolders. */
async function list(folder, { recursive = false, extension = '' } = {}) {
  const entries = await readdir(path.join(root, folder), { withFileTypes: true, recursive });
  return entries
    .filter((entry) => entry.isFile() && !entry.name.startsWith('.') && entry.name.endsWith(extension))
    .map((entry) => path.posix.join(path.relative(root, entry.parentPath).split(path.sep).join('/'), entry.name));
}

test('is a public package with no runtime dependencies', () => {
  assert.equal(manifest.name, '@astra-spec/brand');
  assert.match(manifest.version, /^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/);
  assert.equal(manifest.license, 'BSD-3-Clause AND OFL-1.1');
  assert.equal(manifest.publishConfig.access, 'public');
  assert.equal(manifest.repository.url, 'git+https://github.com/astra-project/brand.git');
  assert.equal(manifest.dependencies, undefined);
  assert.equal(manifest.devDependencies, undefined);
});

test('ships the project licence and a licence for every font', async () => {
  assert.match(await read('LICENSE'), /^BSD 3-Clause License$/m);
  for (const family of ['Alegreya', 'Newsreader', 'Quattrocento']) {
    assert.match(await read(`fonts/OFL-${family}.txt`), /SIL OPEN FONT LICENSE Version 1\.1/);
  }
});

test('declares every web font file once, from fonts.css', async () => {
  const css = await read('fonts/web/fonts.css');
  const faces = [...css.matchAll(/@font-face\s*\{([^}]*)\}/g)].map(([, body]) => ({
    family: body.match(/font-family:\s*"([^"]+)"/)?.[1],
    source: body.match(/src:\s*url\("\.\/([^"]+\.woff2)"\)\s*format\("woff2"\)/)?.[1],
    range: body.match(/unicode-range:\s*([^;]+);/)?.[1],
  }));
  const files = await list('fonts/web', { extension: '.woff2' });

  assert.deepEqual(faces.map((face) => `fonts/web/${face.source}`).sort(), files.sort());
  assert.deepEqual(
    [...new Set(faces.map((face) => face.family))].sort(),
    ['Alegreya', 'Newsreader', 'Quattrocento'],
  );
  for (const face of faces) {
    const data = await readFile(path.join(root, 'fonts/web', face.source));
    assert.equal(data.subarray(0, 4).toString('ascii'), 'wOF2', face.source);
    // Split faces name their characters, so browsers fetch only what a page uses.
    if (face.family !== 'Quattrocento') assert.match(face.range ?? '', /^U\+[0-9A-F]{4}/, face.source);
  }

  // Each role's stack leads with the face the brand assigns to it.
  const stacks = Object.fromEntries(
    [...css.matchAll(/--astra-brand-font-([a-z]+):\s*"([^"]+)"/g)].map(([, role, family]) => [role, family]),
  );
  assert.deepEqual(stacks, {
    heading: 'Quattrocento',
    label: 'Alegreya',
    body: 'Newsreader',
    mono: 'IBM Plex Mono',
  });
});

test('ships Quattrocento unmodified, as its Reserved Font Name requires', async () => {
  assert.match(await read('fonts/OFL-Quattrocento.txt'), /Reserved Font Name Quattrocento/);
  for (const weight of ['Regular', 'Bold']) {
    const [web, full] = await Promise.all(
      [`fonts/web/Quattrocento-${weight}.woff2`, `fonts/Quattrocento-${weight}.woff2`].map((file) =>
        readFile(path.join(root, file)),
      ),
    );
    assert.ok(web.equals(full), `Quattrocento-${weight} differs from the original`);
  }
});

test('colors.css carries every colour of colors.json', async () => {
  const tokens = JSON.parse(await read('tokens/colors.json'));
  const css = await read('tokens/colors.css');
  for (const scheme of ['light', 'dark']) {
    for (const [role, token] of Object.entries(tokens[scheme])) {
      if (role.startsWith('$')) continue;
      assert.match(css, new RegExp(`--astra-brand-${scheme}-${role}:\\s*${token.$value};`, 'i'));
    }
  }
});

test('resolves every export to a packed file or folder', async () => {
  for (const [subpath, target] of Object.entries(manifest.exports)) {
    const pattern = target.includes('*');
    const file = target.replace(/^\.\//, '').replace(/\*.*$/, '');
    const info = await stat(path.join(root, file));
    assert.ok(pattern ? info.isDirectory() : info.isFile(), `${subpath} -> ${target}`);
  }
});

test('packs the web assets and nothing else', async () => {
  const { stdout } = await promisify(execFile)(
    'npm',
    ['pack', '--dry-run', '--json', '--ignore-scripts'],
    { cwd: root, env: { ...process.env, npm_config_update_notifier: 'false' } },
  );
  // npm 10 reports an array of packs; npm 11 and later key them by name.
  const report = JSON.parse(stdout);
  const [pack] = Array.isArray(report) ? report : Object.values(report);
  const packed = pack.files.map((file) => file.path).sort();

  // The full fonts, the PNG renders and the social card stay in the repository.
  const expected = [
    'LICENSE',
    'README.md',
    'package.json',
    'tokens/colors.css',
    'tokens/colors.json',
    ...(await list('fonts', { extension: '.txt' })),
    ...(await list('fonts/web')),
    ...(await list('logo', { extension: '.svg' })),
    ...(await list('icons')),
  ].sort();
  assert.deepEqual(packed, expected);
});

import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import test from 'node:test';

test('every public guide has a built page and the maintenance notes stay private', () => {
  for (const file of readdirSync('src/content/docs')) {
    if (!file.endsWith('.md')) continue;
    const slug = file.slice(0, -3);
    const html = readFileSync('dist/' + slug + '/index.html', 'utf8');
    assert.match(html, /<h1[ >]/, slug);
    assert.ok(html.includes('href="https://rulepack.vercel.app/' + slug + '/"'), slug);
  }
  assert.ok(!readdirSync('dist').includes('maintaining'));
});

test('the changelog contains the latest release', () => {
  const release = readFileSync('../CHANGELOG.md', 'utf8').match(/^## (v[\d.]+)/m)[1];
  assert.ok(readFileSync('dist/changelog/index.html', 'utf8').includes(release));
});

test('the home page renders header, footer, interactive demo, and valid internal links', () => {
  const html = readFileSync('dist/index.html', 'utf8');
  assert.match(html, /<header[\s>]/);
  assert.match(html, /<footer[\s>]/);
  assert.ok(html.includes('id="toggle-fix"'));
  assert.ok(html.includes('id="copy-install"'));
  assert.ok(html.includes('uv tool install rulepack'));

  const internalHrefs = [...html.matchAll(/href="(\/[^"#?]*)"/g)].map((m) => m[1]);
  assert.ok(internalHrefs.length >= 10, 'expected navigation and footer links');
  for (const href of new Set(internalHrefs)) {
    const target = href === '/' ? 'dist/index.html'
      : href.endsWith('/') ? `dist${href}index.html`
      : `dist${href}`;
    assert.ok(existsSync(target), `missing built target for ${href}`);
  }
});

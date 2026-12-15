import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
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

import assert from 'node:assert/strict';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join } from 'node:path';
import test from 'node:test';

function collectMarkdownSlugs(dir, prefix = '') {
  const slugs = [];
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, entry.name);
    if (entry.isDirectory()) {
      slugs.push(...collectMarkdownSlugs(full, prefix ? `${prefix}/${entry.name}` : entry.name));
    } else if (entry.name.endsWith('.md')) {
      const base = entry.name.slice(0, -3);
      slugs.push(prefix ? `${prefix}/${base}` : base);
    }
  }
  return slugs;
}

test('every public doc page has a built page and maintenance notes stay private', () => {
  const slugs = collectMarkdownSlugs('src/content/docs');
  assert.ok(slugs.length >= 14, 'expected quick-starts, learn, guides, reference, and changelog');
  for (const slug of slugs) {
    const html = readFileSync(`dist/${slug}/index.html`, 'utf8');
    assert.match(html, /<h1[ >]/, slug);
    assert.ok(html.includes(`href="https://rulepack.vercel.app/${slug}/"`), slug);
  }
  assert.ok(!readdirSync('dist').includes('maintaining'));
});

test('legacy doc URLs have redirects', () => {
  const legacySlugs = [
    'overview', 'getting-started', 'configuration', 'packs', 'lint',
    'agent-hooks', 'init', 'own-checks', 'writing-a-pack',
    'pre-commit', 'github-action', 'latency-experiment',
  ];
  for (const slug of legacySlugs) {
    assert.ok(existsSync(`dist/${slug}/index.html`), `missing redirect for /${slug}/`);
  }
});

test('the changelog contains the latest release', () => {
  const release = readFileSync('../CHANGELOG.md', 'utf8').match(/^## (v[\d.]+)/m)[1];
  assert.ok(readFileSync('dist/changelog/index.html', 'utf8').includes(release));
});

test('the home page renders header, footer, interactive AST inspector, theme toggle, and valid internal links', () => {
  const html = readFileSync('dist/index.html', 'utf8');
  assert.match(html, /<header[\s>]/);
  assert.match(html, /<footer[\s>]/);
  assert.ok(html.includes('id="toggle-fix"'));
  assert.ok(html.includes('id="copy-install"'));
  assert.ok(html.includes('id="theme-toggle"'));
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

import { mkdirSync, readdirSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs';

// Keep the existing release pins and Read the Docs build on the same sources.
export function syncDocs() {
  const output = 'src/content/docs';
  mkdirSync(output, { recursive: true });
  const stale = new Set(readdirSync(output).filter(file => file.endsWith('.md')));
  for (const file of readdirSync('../docs')) {
    if (!file.endsWith('.md') || file === 'maintaining.md') continue;
    const name = file === 'index.md' ? 'overview.md' : file;
    const source = file === 'changelog.md' ? '../CHANGELOG.md' : '../docs/' + file;
    const [heading, ...body] = readFileSync(source, 'utf8').split(/\r?\n/);
    const title = name === 'overview.md' ? 'Overview' : heading.replace(/^# /, '');
    const markdown = body.join('\n')
      .replace(/\]\(([\w-]+)\.md/g, '](/$1/')
      .replace(/^!!! warning\n    (.+)$/gm, ':::caution\n$1\n:::');
    const page = '---\ntitle: ' + JSON.stringify(title) + '\n---\n' + markdown;
    const path = output + '/' + name;
    if (!stale.delete(name) || readFileSync(path, 'utf8') !== page) writeFileSync(path, page);
  }
  for (const file of stale) unlinkSync(output + '/' + file);
}

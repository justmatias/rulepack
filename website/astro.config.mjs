import { readFileSync, writeFileSync } from 'node:fs';
import starlight from '@astrojs/starlight';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'astro/config';
import linksValidator from 'starlight-links-validator';

const changelog = readFileSync('../CHANGELOG.md', 'utf8');
writeFileSync('src/content/docs/changelog.md', changelog.replace(/^# CHANGELOG/, '---\ntitle: Changelog\n---'));

export default defineConfig({
  site: 'https://rulepack.vercel.app',
  vite: { plugins: [tailwindcss()] },
  integrations: [
    starlight({
      title: 'rulepack',
      logo: { src: './public/mark.svg', alt: 'rulepack' },
      favicon: '/mark.svg',
      head: [
        { tag: 'link', attrs: { rel: 'preconnect', href: 'https://fonts.googleapis.com' } },
        { tag: 'link', attrs: { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: '' } },
        {
          tag: 'link',
          attrs: {
            rel: 'stylesheet',
            href: 'https://fonts.googleapis.com/css2?family=Geist+Mono:wght@400;500;600&family=Geist:wght@400;500;600;700;800&display=swap',
          },
        },
      ],
      customCss: ['./src/docs.css'],
      plugins: [linksValidator()],
      social: [{ icon: 'github', label: 'GitHub', href: 'https://github.com/justmatias/rulepack' }],
      sidebar: [
        'overview', 'getting-started',
        { label: 'Guides', items: [
          'configuration', 'packs', 'lint', 'latency-experiment',
          'own-checks', 'init', 'writing-a-pack',
        ] },
        { label: 'Automation', items: ['pre-commit', 'github-action', 'agent-hooks'] },
        'reference', 'changelog',
      ],
    }),
  ],
});

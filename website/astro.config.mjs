import { readFileSync, writeFileSync } from 'node:fs';
import starlight from '@astrojs/starlight';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'astro/config';
import linksValidator from 'starlight-links-validator';

const changelog = readFileSync('../CHANGELOG.md', 'utf8');
writeFileSync('src/content/docs/changelog.md', changelog.replace(/^# CHANGELOG/, '---\ntitle: Changelog\n---'));

export default defineConfig({
  site: 'https://rulepack.vercel.app',
  redirects: {
    '/overview/': '/learn/why-rulepack/',
    '/getting-started/': '/quick-starts/cli/',
    '/configuration/': '/learn/scanning-and-overrides/',
    '/packs/': '/learn/packs-and-sources/',
    '/lint/': '/learn/scanning-and-overrides/',
    '/agent-hooks/': '/learn/agent-hooks/',
    '/init/': '/guides/scaffold-repository/',
    '/own-checks/': '/guides/write-local-checks/',
    '/writing-a-pack/': '/guides/publish-a-pack/',
    '/pre-commit/': '/guides/run-in-pre-commit/',
    '/github-action/': '/guides/run-in-github-actions/',
    '/latency-experiment/': '/guides/profile-latency/',
  },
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
        {
          label: 'Quick starts',
          items: ['quick-starts/cli', 'quick-starts/agent-hooks', 'quick-starts/ci'],
        },
        {
          label: 'Learn',
          items: [
            'learn/why-rulepack',
            'learn/checks-and-tests',
            'learn/packs-and-sources',
            'learn/scanning-and-overrides',
            'learn/agent-hooks',
          ],
        },
        {
          label: 'Guides',
          items: [
            'guides/scaffold-repository',
            'guides/write-local-checks',
            'guides/publish-a-pack',
            'guides/run-in-pre-commit',
            'guides/run-in-github-actions',
            'guides/profile-latency',
          ],
        },
        'reference',
        'changelog',
      ],
    }),
  ],
});

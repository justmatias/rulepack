import starlight from '@astrojs/starlight';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'astro/config';
import linksValidator from 'starlight-links-validator';
import { syncDocs } from './sync-docs.mjs';

syncDocs();

export default defineConfig({
  site: process.env.VERCEL_PROJECT_PRODUCTION_URL
    ? 'https://' + process.env.VERCEL_PROJECT_PRODUCTION_URL
    : undefined,
  vite: { plugins: [tailwindcss()] },
  integrations: [
    starlight({
      title: 'rulepack',
      favicon: '/mark.svg',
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

# Rulepack website

Use Node.js 24 and npm. From the repository root run

```sh
cd website
npm ci
npm run build
npm test
npm run dev
```

Open http://localhost:4321. Edit the landing page in `src/pages/index.astro`.
Edit guides in the repository's `docs/` directory and restart the dev server.
The build generates `src/content/docs/` from those guides and the release
changelog. Add new public guides to the sidebar in `astro.config.mjs`.
The Documentation job builds both sites on pull requests and main.

## Deploy with Vercel

Import the GitHub repository into Vercel. Set the root directory to
`website`, the framework to Astro, Node.js to 24.x and the production branch
to `main`. Keep **Include source files outside of the Root Directory in the
Build Step** enabled for the shared Markdown and changelog. Leave the ignored
build step unset so documentation-only changes trigger builds. Keep system
environment variables exposed for the production sitemap.

Vercel's Git integration builds previews for pull requests and publishes
production deployments from main. No GitHub deployment token is needed.
For a project created before this branch lands, main lacks the website
directory. Deploy the PR branch as a preview and verify the landing page,
search and reference links before switching any public links. Read the Docs
continues serving existing URLs during rollout.

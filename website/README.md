# Rulepack website

The repository's `mise.toml` pins Node.js 24. From the repository root run

```sh
mise run docs   # npm ci, npm run build and npm test in website/
cd website
mise exec -- npm run dev
```

Open http://localhost:4321. Edit the landing page in `src/pages/index.astro`.
Edit Markdown guides in `src/content/docs/`. Give each page a title in its
frontmatter and add it to the sidebar in `astro.config.mjs`. The dev server
picks up guide edits automatically. The changelog page is generated from the
repository's release changelog at startup.

The Documentation job builds the site and checks links on pull requests
and pushes to main. A failed build blocks release versioning.

## Deployment

Vercel's Git integration creates pull request previews and publishes
[rulepack.vercel.app](https://rulepack.vercel.app/) from `main`. The project
uses the Astro preset, Node.js 24.x and `website` as its root. Keep **Include
source files outside of the Root Directory in the Build Step** enabled so
the build can read the release changelog.

---
title: "CLI quick start"
description: "Install rulepack, select a shared pack, and run your first scan."
---

Install `rulepack`, pin a [pack](/learn/packs-and-sources/#pack) from a [source](/learn/packs-and-sources/#source), and run your first [scan](/learn/scanning-and-overrides/#scan) in under two minutes.

Replace the example URL, ref, and pack names with values from a source you trust.

## 1. Install

You need [`uv`](https://docs.astral.sh/uv/) and `git`.

```bash
uv tool install rulepack
rulepack --version
```

Or run any command without installing via `uvx rulepack <command>`.

## 2. Initialize your repository

From your repository root, create `.rulepack.toml`:

```bash
rulepack init
```

Add a [source](/learn/packs-and-sources/#source) and select [packs](/learn/packs-and-sources/#pack) in `.rulepack.toml`:

```toml
packs = ["team/python-core", "team/testing"]

[sources.team]
git = "https://github.com/your-org/rules"
ref = "v1.0.0"
```

## 3. Lock sources and inspect packs

Pin each Git source in the [lock](/learn/packs-and-sources/#lock) and list available packs:

```bash
rulepack packs lock
rulepack packs list
```

See [`rulepack init`](/reference/#rulepack-init) and [`rulepack packs lock`](/reference/#commands).

## 4. Run a scan

```bash
rulepack lint
```

See [`rulepack lint`](/reference/#rulepack-lint) for `--changed`, explicit file paths, and `--json`.

## 5. Commit the configuration

```bash
git add .rulepack.toml rulepack.lock
git commit -m "ci: add rulepack checks"
```

## Next steps

- Understand the mental model in [Why rulepack](/learn/why-rulepack/).
- Add automatic feedback in [Agent hooks quick start](/quick-starts/agent-hooks/) or [CI & pre-commit quick start](/quick-starts/ci/).

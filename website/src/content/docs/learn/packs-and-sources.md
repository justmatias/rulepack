---
title: "Packs, sources, and locks"
description: "Share checks across repositories and pin exact commits for deterministic scans."
---

## The problem

Copying YAML rule files into every repository causes drift: one repo gets a bug fix while five others keep the old rule. Fetching the latest `main` branch on every CI run causes surprise build breaks.

## Source

A **source** is a Git repository or local directory with a `packs.toml` manifest at its root. Your `.rulepack.toml` declares sources under `[sources.<name>]`:

```toml
[sources.team]
git = "https://github.com/your-org/rules"
ref = "v1.0.0"

[sources.local]
path = "../team-rules"
```

A source name can't be empty or contain `/`. Path sources are never locked. Neither `git` nor `ref` may start with a hyphen (`-`).

## Pack

A **pack** is a named list of [checks](/learn/checks-and-tests/#check) declared in a source's `packs.toml`:

```toml
[packs.python-core]
checks = ["no-bare-except", "no-swallowed-exception"]
```

A consumer selects packs as `<source>/<pack>` in `.rulepack.toml`, or `<source>/*` to select every pack the source offers. Use [`rulepack packs list`](/reference/#commands) to inspect available packs and checks.

## Lock

The **lock** (`rulepack.lock`, next to `.rulepack.toml`) records each Git source's `git`, `ref`, and the exact `commit` it resolved to. Always commit `.rulepack.toml` and `rulepack.lock` together.

- [`rulepack lint`](/reference/#rulepack-lint) never writes `rulepack.lock`; it fails if a selected Git source is missing or out of sync.
- [`rulepack packs lock`](/reference/#commands) resolves new or changed refs while keeping matching pins intact.
- [`rulepack packs upgrade`](/reference/#commands) moves branch sources to their newest commit and version-tag sources to the newest stable tag, and reports each changed or removed pin and configured ref, even when the lock already matches. It also pins the other sources that `packs lock` would and drops removed ones. When a tag moves, it also updates `ref` in `.rulepack.toml` ([Upgrading sources](/reference/#upgrading-sources)).

Before saving any selection or lockfile, rulepack validates all selected packs together: if two packs define the same check ID or an [override](/learn/scanning-and-overrides/#override) references a missing check, neither file changes.

<details>
<summary>Aside: Local source cache and offline runs</summary>

Locked commits are extracted atomically into `$XDG_CACHE_HOME/rulepack/sources/` (default `~/.cache/rulepack/sources/`). The checks read from each commit are cached in `$XDG_CACHE_HOME/rulepack/catalogs/`, so later runs skip parsing the source's YAML. Once cached, [`rulepack lint`](/reference/#rulepack-lint) needs no network access. Network Git calls time out after 60 seconds by default (`RULEPACK_GIT_TIMEOUT` overrides this). See [Pack sources reference](/reference/#pack-sources).

</details>

## What this unlocks

With packs pinned in `rulepack.lock`, learn how rulepack selects files and handles exceptions in [Scanning and overrides](/learn/scanning-and-overrides/).

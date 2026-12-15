---
title: "Overview"
---

rulepack runs [ast-grep](https://ast-grep.github.io/) checks from shared, versioned rule packs in any repo: on the command line, in pre-commit, in CI and inside coding agents as they edit.

## Why

Agents write more of the code now, and reviewing it means correcting the same preferences again and again: a naming habit, a test layout, an exception style. If an agent writes the code and you review it, it should write the code the way you would.

Prose rules in Markdown help, but an agent follows them only some of the time. rulepack turns those preferences into static, deterministic checks wherever a check can express them, so a broken rule fails the same way every time and the agent fixes it before you see the diff. Packs make the rules portable: write the checks once in a source repo, version them, and select them from any repo. Each repo pins the commit it runs in a lockfile, so a check changes only when the repo updates the pin.

## Concepts

| Term | What it is |
| --- | --- |
| **Check** | An ast-grep rule: a YAML file with an `id` that matches a code pattern and reports a message. |
| **Rule test** | A YAML file that lists code the check must accept (`valid`) and reject (`invalid`). |
| **Pack** | A named list of checks, such as `python-core`, declared in a source's `packs.toml`. |
| **Source** | A git repo or local folder that publishes packs. Your config gives it a name, such as `team`. |
| **Lock** | `rulepack.lock` pins each git source to the exact commit its `ref` resolved to. |

Your repo selects packs as `<source>/<pack>` in `.rulepack.toml`, and can keep [checks of its own](/own-checks/) next to them.

## Where to go next

- [Getting started](/getting-started/) sets up a repo in a few minutes.
- [Run checks](/lint/) covers `rulepack lint` day to day.
- [pre-commit](/pre-commit/), [GitHub Actions](/github-action/) and [agent hooks](/agent-hooks/) run the checks automatically.
- [Write a pack](/writing-a-pack/) shares your own checks with other repos.
- The [reference](/reference/) lists every command, flag and configuration key.

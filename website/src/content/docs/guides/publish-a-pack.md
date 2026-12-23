---
title: "Write and publish a pack"
description: "Package ast-grep checks into a shared Git source, validate examples, and decide what belongs in checks vs prose."
---

Publish a [source](/learn/packs-and-sources/#source) repository containing named [packs](/learn/packs-and-sources/#pack) that any consumer repository can pin.

**Assumes:** [Checks and rule tests](/learn/checks-and-tests/), [Packs, sources, and locks](/learn/packs-and-sources/).

## 1. Declare `packs.toml`

At the root of your source repository, declare each pack and its [check](/learn/checks-and-tests/#check) IDs:

```toml
private = []

[packs.python-core]
checks = ["no-bare-except", "no-swallowed-exception"]
```

Place checks in `lint/rules/` and [rule tests](/learn/checks-and-tests/#rule-test) in `lint/rule-tests/`.

## 2. Validate before publishing

Run [`rulepack packs validate`](/reference/#rulepack-packs-validate):

```bash
rulepack packs validate
```

Validation fails if any exported check lacks a `valid` or `invalid` example, or if a check belongs to neither a pack nor `private`. When those checks pass, it runs the source's rule tests and fails if any of them fails.

## 3. Test from a consumer repo

Point a consumer's `.rulepack.toml` at your local folder before pushing to Git:

```toml
packs = ["shared/python-core"]

[sources.shared]
path = "../shared-rules"
```

Run [`rulepack packs list`](/reference/#commands) and [`rulepack lint`](/reference/#rulepack-lint). Push to Git and tag a version (such as `v1.0.0`) when ready.

## Instructions or checks?

Agents load prose files (`AGENTS.md`, `CLAUDE.md`) into every conversation, so every rule there costs context. Put each rule where it pays for itself:

- **Keep in prose**: judgment calls a pattern cannot decide, repo orientation context, and preventive warnings for irreversible mistakes.
- **Put in checks**: anything a syntax pattern can decide, rules that must hold in pre-commit and CI, and anything you repeat in review. Put the rationale in the check's `note` so agents read it only when triggered.

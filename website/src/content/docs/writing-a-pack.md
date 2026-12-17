---
title: "Write a pack"
---

A pack source is a git repository or local folder. Put `packs.toml` in its root and add ast-grep YAML checks in `lint/rules/`. Use each check's YAML `id` in the manifest.

Rule and rule test IDs must be non-empty YAML strings. Quote IDs such as `"0123"` and `"false"` so YAML reads them as strings.

```toml
[packs.python-core]
checks = ["no-bare-except"]
```

Put YAML rule tests in `lint/rule-tests/` and match each test's `id` to its check. Run [the local rule tests](/own-checks/#test-it) with ast-grep and `rulepack packs validate` in the source repository to check the manifest.

To require tests for every check you ship, set this in the source repository's `.rulepack.toml`:

```toml
[source_lint]
require_examples = true
```

`rulepack packs validate` then fails for each check a pack lists that has no `valid` or no `invalid` example. Examples count across every test file and YAML document with the check's `id`, so a check's cases can be split across files. Checks listed only in `private` need none, and consumers never run this check. See the [pack source reference](/reference/#pack-sources) for custom paths and private checks.

To try the source from a consumer repository, add it to `.rulepack.toml` and select a pack.

```toml
packs = ["shared/python-core"]

[sources.shared]
path = "../shared-rules"
```

Run `rulepack packs list` to confirm the pack is visible, then run `rulepack lint`. To share the pack, push the source to git and have consumers configure its URL and ref. See [Pack sources and the lockfile](/packs/) for pinning and upgrades.

If an old pin contains an invalid ID and blocks a preview, set the source's `ref` to a corrected version and run `rulepack packs update <source>` to refresh the pin.

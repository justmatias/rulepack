---
title: "Pack sources and the lockfile"
---

Use `rulepack packs list` to see the packs and check IDs offered by each source.

Commit `.rulepack.toml` and `rulepack.lock` together. `rulepack lint` never writes the lock: it fails and tells you to run `rulepack packs lock` when a selected git source is missing from the lock or its `git` or `ref` no longer matches the config.

Before saving a selection or lockfile, rulepack checks all selected packs together. If two packs define the same check ID or a `pack_overrides` entry names a check the selection no longer provides, both files stay unchanged. Update and upgrade previews apply the same checks. A named update checks other selected packs at their existing pins and skips unrelated, unselected sources.

- **Select or drop a pack.** Run `rulepack packs add team/testing` to select a pack: it checks the name against the source's `packs.toml`, adds it to `packs` and locks the source. Add `--source NAME=URL@REF` to declare a new source in the same step. `rulepack packs remove team/testing` deselects it, and also drops the source and its pin when no selected pack uses it anymore.
- **Add a source.** Add a `[sources.<name>]` table, then run `rulepack packs lock`. It pins the new source and keeps the existing pins. A source is either a git repo (`git` and `ref`) or a local folder (`path`, relative to the config file). Path sources are not locked.
- **Update a pin.** Change `ref` and run `rulepack packs lock`, or keep the ref and run `rulepack packs update` (every source) or `rulepack packs update team` (one) to re-resolve a branch or a moved tag.
- **Upgrade to the newest version.** Run `rulepack packs upgrade` (every source) or `rulepack packs upgrade team` (one). A version like `v7.4.0` moves to the newest stable version, including major ones, and a branch gets pinned to its newest commit. A commit or any other tag stays as it is. The command prints the rule changes and updates `.rulepack.toml` and `rulepack.lock`. Add `--dry-run` to see the changes without writing them.
- **Preview an update.** Run `rulepack packs update --dry-run` to see the current and proposed commits and the rule changes in selected packs. With no source names, it also lists pins that the update will remove because their sources are no longer configured as Git sources. A named update keeps all other pins. It fails, as `lint` would, when the proposed commit can't build a selected pack. When the current commit can't build one, it says the rule diff is unavailable and lists the proposed checks instead. The project config and lockfile stay unchanged.

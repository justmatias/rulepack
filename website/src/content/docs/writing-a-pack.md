---
title: "Write a pack"
---

A pack source is a git repository or local folder. Put `packs.toml` in its root and add ast-grep YAML checks in `lint/rules/`. Use each check's YAML `id` in the manifest.

Rule and rule test IDs must be non-empty YAML strings. Quote IDs such as `"0123"` and `"false"` so YAML reads them as strings.

```toml
[packs.python-core]
checks = ["no-bare-except"]
```

Put YAML rule tests in `lint/rule-tests/` and match each test's `id` to its check. Run `rulepack packs validate` in the source repository to check the manifest, verify example coverage and execute the source's rule tests.

`rulepack packs validate` fails for each check a pack lists that has no `valid` or no `invalid` example, and then runs the source's configured rule tests with `ast-grep test --skip-snapshot-tests` using the bundled `ast-grep` executable. Examples count across every test file and YAML document with the check's `id`, including nested files, so a check's cases can be split across files. Checks listed only in `private` need none, and consumers never run this check. See the [pack source reference](/reference/#pack-sources) for custom paths and private checks.

To try the source from a consumer repository, add it to `.rulepack.toml` and select a pack.

```toml
packs = ["shared/python-core"]

[sources.shared]
path = "../shared-rules"
```

Run `rulepack packs list` to confirm the pack is visible, then run `rulepack lint`. To share the pack, push the source to git and have consumers configure its URL and ref. See [Pack sources and the lockfile](/packs/) for pinning and upgrades.

If an old pin contains an invalid ID and blocks a preview, set the source's `ref` to a corrected version and run `rulepack packs lock` to refresh the pin.

## Instructions or checks?

Agents load instructions such as `AGENTS.md` into every conversation, so each rule there costs context even on unrelated tasks. A check runs only on the files it matches and reports the exact location. Put each piece of guidance where it pays for itself.

Keep in instructions:

- Judgment calls a check cannot decide, such as which of two designs fits the codebase.
- Context an agent needs before it can act, such as where the entrypoint is or which command validates a change.
- Preventive guidance for costly mistakes, even when a check also catches some of them. An instruction can stop the edit; a check reports it only after the edit is made.

Put in checks:

- Anything a pattern can decide, such as naming, imports, forbidden calls and file layout.
- Rules that must hold in pre-commit and CI, not only in an agent session.
- Anything you would otherwise repeat in review.

Don't repeat a rule in instructions once a check enforces it. Put the reason in the check's `note` instead. Hooks show it with [`--notes`](/agent-hooks/), and `rulepack lint --json` includes it on each finding, so an agent reads the explanation only when it breaks the rule.

### Worked example

Before, all in `AGENTS.md`:

```text
Never call print(); use the logger.
Pick the log level for whoever acts on the line: warning when an operator must act, info for normal milestones, debug for developers.
Never log request bodies. They can contain customer credentials, and our logs are shipped to a third-party service.
```

After, the first line becomes a `no-print` check in the pack's `lint/rules/` with `severity: error` and a `note` that says to use the logger, plus `valid` and `invalid` examples in `lint/rule-tests/`. `AGENTS.md` keeps the other two lines. Choosing a log level is a judgment call. A check can't reliably tell which variable holds a request body, and a leaked credential can't be recalled from a third-party service, so that warning stays where it prevents the mistake.

### Coverage and exceptions

- **Pre-commit and CI.** The `post-edit` hook reports errors and `stop` reports warnings by default, but these thresholds change only what an agent sees during a session. pre-commit runs `rulepack lint --files` on the staged files and CI runs `rulepack lint` on the project, and a finding at any severity fails both. See [Agent hooks](/agent-hooks/) and [pre-commit](/pre-commit/).
- **When hooks are unavailable.** Hooks run only in agents that support them and in projects with a `.rulepack.toml` or personal rules. When a scan times out or fails, the hook warns on stderr and lets the agent continue (see [When hooks run](/agent-hooks/#when-hooks-run)). Don't rely on a hook as the only guard for a rule; pre-commit and CI catch what a session missed.
- **Personal rules.** [Personal rules](/agent-hooks/#personal-rules) in `~/.config/rulepack/lint/rules/` apply to your own agent sessions in every repo, but `rulepack lint`, pre-commit and CI leave them out unless you pass `--personal-rules`. Put any rule the team must follow in a pack.

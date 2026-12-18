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

`rulepack packs validate` fails for each check a pack lists that has no `valid` or no `invalid` example. Examples count across every test file and YAML document with the check's `id`, so a check's cases can be split across files. Checks listed only in `private` need none, and consumers never run this check. See the [pack source reference](/reference/#pack-sources) for custom paths and private checks.

To try the source from a consumer repository, add it to `.rulepack.toml` and select a pack.

```toml
packs = ["shared/python-core"]

[sources.shared]
path = "../shared-rules"
```

Run `rulepack packs list` to confirm the pack is visible, then run `rulepack lint`. To share the pack, push the source to git and have consumers configure its URL and ref. See [Pack sources and the lockfile](/packs/) for pinning and upgrades.

If an old pin contains an invalid ID and blocks a preview, set the source's `ref` to a corrected version and run `rulepack packs lock` to refresh the pin.

## Instructions or checks?

Both reach the agent, but they cost different things. Instructions are loaded
into every conversation, so a rule repeated there consumes context on unrelated
tasks. Checks run when they are relevant and report exact locations. Keep each
piece of guidance in the place that pays for it.

Keep in instructions:

- judgment calls a check cannot decide, such as which of two designs fits a codebase;
- context an agent needs to act at all: where the entrypoint is, which command validates a change;
- preventive guidance for costly mistakes, even when a check also catches them
  (an instruction can stop the edit; a check only reports it).

Put in checks:

- anything mechanically decidable: naming, imports, forbidden calls, file layout;
- rules that must hold in CI and pre-commit, not only in an interactive session;
- anything you would otherwise repeat in review.

Do not repeat in instructions a rule a check already enforces; link to it
instead. See [When hooks run](/agent-hooks/#when-hooks-run) for where checks run.

### Worked example

Before, all in `AGENTS.md`:

```text
Never call print(); use the logger. Log lines must carry the request id.
```

After:

- a check, `no-print`, in the pack's `lint/rules/`, with `valid` and `invalid`
  examples in `lint/rule-tests/`;
- the instruction keeps only the judgment call:

```text
When adding a log line, pass the request id as a structured field
(logger.info("sent", extra={"request_id": rid})). Reviewers read that
more closely than the message text.
```

The deterministic half is now enforced on edits, in pre-commit and in CI; the
instruction keeps the part that needs a human decision.

### Coverage and exceptions

- Pre-commit and CI run the full lint even when an interactive hook did not
  report something. A hook threshold (`post-edit` defaults to error, `stop` to
  warning) changes what is shown during a session, not what CI enforces.
- Hooks fail open: if a scan cannot run, the hook stays quiet instead of
  blocking the edit. Never rely on a hook as the only guard for a rule that
  matters - the CI run is the backstop.
- Personal rules (see [Personal rules](/agent-hooks/#personal-rules)) apply on
  one machine across projects. They are not a substitute for team rules in the
  pack: team-wide rules belong in the pack so every consumer and CI gets them.

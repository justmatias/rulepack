---
title: "Agent hooks"
description: "Give coding agents immediate, bounded, session-attributed check feedback."
---

## The problem

Waiting for CI or human review to catch a violated [check](/learn/checks-and-tests/#check) wastes a full review cycle. Dumping every pre-existing lint warning in a file into an agent's context distracts it from the current task.

## Agent hook

An **agent hook** runs rulepack inside a coding agent's lifecycle so the agent fixes violations before you see the diff:

- [`rulepack hook post-edit`](/reference/#agent-hooks) scans the files the agent just edited. By default it reports `error` findings and defers `warning` findings to `stop`.
- [`rulepack hook stop`](/reference/#agent-hooks) scans the files with uncommitted changes, including untracked ones, when the agent finishes its turn. By default it reports `error` and `warning` findings. Outside a Git repository it does not scan.

Engine errors (including malformed ast-grep output) are always reported. Pass `--min-severity hint` to include `info` and `hint` findings.

Each finding is one line, `path:line rule: message`, after any engine errors and ordered by severity, path and line. A report prints each rule and message once: later findings with the same rule and message print as `path:line rule`. The report is bounded to 600 characters for `post-edit` and 1600 characters for `stop`. It stops at the first line that does not fit and ends with how many lines it left out and the exact `rulepack lint --json` command that retrieves full details.

## Session attribution

In a Git repository with a `HEAD` commit, **session attribution** intersects scan findings with uncommitted changed line ranges relative to `HEAD` plus untracked files:

- **Excluded**: findings on untouched lines in an edited file, and findings in files modified only in earlier commits on the branch.
- **Included**: findings overlapping uncommitted added or modified lines, lines adjacent to uncommitted deletions, and all findings in untracked files.
- **Deduplication**: with a session ID, `post-edit` and `stop` share a finding history per project so each finding is reported once per session until it is fixed and reintroduced.

Standalone [`rulepack lint`](/reference/#rulepack-lint), pre-commit, and CI do not apply session attribution. They report every violation in scope, unless you pass [`--changed --changed-lines`](/learn/scanning-and-overrides/#changed-lines), which compares against the merge base instead of `HEAD`.

<details>
<summary>Aside: Attribution limits and session history details</summary>

- Lines committed during the session count as earlier commits and drop out of hook reports.
- Attribution compares against `HEAD`, so lines already uncommitted when the session started are included.
- A renamed file counts as a new file.
- An edit that causes a finding on an untouched line (such as an unused import after a deletion) is omitted by hooks, though `rulepack lint` still reports it.
- Outside Git (where only `post-edit` scans), before the first commit, or on Git timeout, attribution falls back to all findings in the scanned files.
- Histories hold up to 256 files and 256 findings per file across the 128 most recent sessions, stored in `$XDG_CACHE_HOME/rulepack/hook/`.

</details>

## Personal rule

A **personal rule** is an ast-grep check placed in `~/.config/rulepack/lint/rules/`. Hooks scan with personal rules alongside repo checks and selected packs, even in repos without a `.rulepack.toml`. Project rules with the same `id` take precedence. So do selected pack checks, unless disabled or set to `severity: off`.

Personal rules are excluded from `rulepack lint`, pre-commit, and CI by default; pass `--personal-rules` to include them on demand.

## Troubleshooting

Run [`rulepack hook doctor`](/reference/#commands) from your project root to verify `.rulepack.toml` / personal rules, hook JSON syntax, `PATH` resolution, event names, and tool matchers across Claude Code, Codex, Cursor, and Antigravity.

It also reads each harness's project and user hook files together, and prints `CHECK` in three cases:

- `post-edit` or `stop` is registered more than once. The message names each place.
- Only one of `post-edit` and `stop` is registered. The message names the missing one.
- The project is outside a Git repository, so `stop` does not scan. `post-edit` leaves `warning` findings to `stop` by default; `rulepack hook post-edit --min-severity warning` reports them.

These are not failures and do not change the exit code. Keep the setup if you meant it.

## What this unlocks

Ready to wire hooks up? Follow the [Agent hooks quick start](/quick-starts/agent-hooks/) or read the full [Agent hooks reference](/reference/#agent-hooks) for exact exit codes and harness JSON formats.

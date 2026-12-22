---
title: "Agent hooks"
---

Agent hooks show the checks' findings to a coding agent while it works, so it fixes them in the same session, before you see the diff.

- `rulepack hook post-edit` scans the files the agent just edited.
- `rulepack hook stop` scans the changed files when the agent finishes its turn.

Both read the agent's hook payload on stdin. Claude Code and Codex pass the hook's stderr to the model when it exits 2. See [When hooks run](#when-hooks-run) for exit codes and warnings.

By default, agent hooks filter findings by severity so low-severity checks do not interrupt every edit:

- `post-edit` reports `error` findings and defers `warning` findings to `stop`.
- `stop` reports `error` and `warning` findings.
- Engine errors (such as a broken rule) and findings with a missing or unrecognized severity are always reported.
- Standalone `rulepack lint`, pre-commit and CI keep the full verdict and fail on every enabled severity.

To retain full feedback (including `info` and `hint`), pass `--min-severity hint` on the hook command, for example `rulepack hook stop --min-severity hint`. Each event has its own command, so each keeps its own level.

Findings are grouped by project, file, rule and message. Unique single-line matches collapse into line numbers and ranges (such as `Lines 1-10.`); multi-line matches and multiple matches on the same line keep `start_line:start_column-end_line:end_column` so every location stays unambiguous. Lines and columns are one-based, columns count Unicode code points, and the end is exclusive.

Hook output prioritizes engine errors, then findings in files observed during `post-edit` before shell-edit fallback files, then by severity (`error`, `warning`, `info`, `hint`), and limits diagnostic text to 600 characters for `post-edit` and 1600 for `stop`. Token counts vary, especially for lists of line numbers. When findings or notes are omitted or truncated, the report ends with an omission summary and a `rulepack lint --json` command that includes ranges and notes. Run it from the root of each edited project. It scans the whole project, including outside Git. For stop reports it uses `--changed`. Both commands include `--personal-rules` when personal rules exist. Add `--notes` to either hook command to show one rule author note per rule ID in each report when budget allows. Notes are flattened to a single line and capped at 240 characters.

## Session attribution and fallback

In a Git repository with a `HEAD` commit, hooks attribute findings to the current session by intersecting scan results with uncommitted changed line ranges relative to `HEAD` plus untracked new files:

- **Excluded from hook reports:** findings on untouched lines in an edited file, and findings in files modified only in earlier commits on the branch.
- **Included in hook reports:** findings overlapping uncommitted added or modified lines, findings on the line before and the line after uncommitted deleted lines, and all findings in untracked files, including ignored ones.
- **Observed edits vs. shell-edit fallback:** `post-edit` records the files it observes in the session state. At `stop`, findings in observed files are prioritized ahead of uncommitted changes in other files (such as shell edits missed by a `post-edit` tool matcher).
- **Attribution limits:**
  - Lines the agent commits during the session count as earlier commits and drop out of hook reports.
  - `stop` only considers files that `rulepack lint --changed` selects, so a file restored to its default-branch contents is not scanned.
  - Attribution compares against `HEAD`, not a session-start snapshot. Both events therefore report findings on lines that were already uncommitted when the session started, and every finding in a file that was already untracked. At `stop`, those files are listed after files observed by `post-edit`.
  - A renamed file counts as a new file, so all of its findings are reported.
  - An edit can cause a finding on an untouched line elsewhere in the file, such as an import that a deletion left unused. Hooks omit that finding; `rulepack lint` still reports it.
  - Outside Git, before the first commit, or when Git fails or runs out of hook time, attribution falls back to reporting all findings in the scanned files.
- **Full lint and CI:** standalone `rulepack lint`, `rulepack lint --changed`, pre-commit and CI do not apply session attribution and still report every violation in scope.

## Claude Code

Add the hooks to `.claude/settings.json`:

```json
{
  "hooks": {
    "PostToolUse": [
      { "matcher": "Edit|MultiEdit|Write", "hooks": [{ "type": "command", "command": "rulepack hook post-edit" }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "rulepack hook stop" }] }
    ]
  }
}
```

## Codex

Add the hooks to `.codex/hooks.json`. Codex edits files with `apply_patch`, and rulepack reads the edited paths from the patch:

```json
{
  "hooks": {
    "PostToolUse": [
      { "matcher": "apply_patch", "hooks": [{ "type": "command", "command": "rulepack hook post-edit" }] }
    ],
    "Stop": [
      { "hooks": [{ "type": "command", "command": "rulepack hook stop" }] }
    ]
  }
}
```

Codex runs a project's hooks only after you trust them: review them with `/hooks`. See the [Codex hooks documentation](https://learn.chatgpt.com/docs/hooks).

## Cursor

Add the hooks to `.cursor/hooks.json`. Cursor 3.34.23 does not pass a hook's stderr or exit code 2 to the agent, and `afterFileEdit` has no response field the agent reads. rulepack skips the scan on `afterFileEdit` and leaves the findings to `stop`. `postToolUse` injects `additional_context` from JSON on stdout. `stop` submits `followup_message` as the next user message. Both exit 0.

`conversation_id` identifies the chat. When `session_id` is missing, rulepack uses `conversation_id`, so post-edit and stop share one history. `generation_id` changes on every user message and is not that key.

```json
{
  "version": 1,
  "hooks": {
    "postToolUse": [
      {
        "command": "rulepack hook post-edit",
        "matcher": "Write|StrReplace|search_replace"
      }
    ],
    "stop": [{ "command": "rulepack hook stop" }]
  }
}
```

## Antigravity

Add this entry to `.agents/hooks.json` in the workspace or `~/.gemini/config/hooks.json` for all workspaces. Make sure `rulepack` is on the agent's PATH.

```json
{
  "rulepack": {
    "PostToolUse": [
      {
        "matcher": "^(write_file|edit_file)$",
        "hooks": [{ "type": "command", "command": "rulepack hook post-edit" }]
      }
    ],
    "Stop": [{ "type": "command", "command": "rulepack hook stop" }]
  }
}
```

The matcher selects successful writes and edits by tool name. Rulepack reads `toolCall.args.Path` relative to `cwd` or as an absolute path. Without `cwd`, it uses the workspace containing the absolute path or the first entry in `workspacePaths`. Both hooks share history by `conversationId`.

[Antigravity hooks](https://antigravity.google/docs/hooks/) use JSON on stdout and exit 0. Post-edit appends bounded findings to the original text in `overwriteResult`. This requires App 2.38.0 or CLI 1.5.22 or later. When the payload omits `result`, rulepack leaves the tool output alone and defers feedback to Stop. Shell edits also rely on Stop. `PostInvocation` has no edited path.

Stop requests one correction with `{"decision":"continue","reason":"..."}` for new findings in changed files. A clean scan, scan failure or `continuationActive: true` lets the agent stop.

## When hooks run

- Hooks run when the project has a `.rulepack.toml` or you have personal rules. To stop hooks, remove the hook entry from the agent's hook settings.
- Hooks read pack sources from the cache. If a locked commit is missing, the hook fetches it within a fixed 10-second budget (below the supported agents' default hook timeouts). Keep the agent's hook timeout above 10 seconds. Run `rulepack packs lock` once after cloning to fill the cache up front.

The following table applies to Claude Code, Codex and Cursor. See [Antigravity](#antigravity) for its JSON responses.

| Case | Exit code | Output |
| --- | --- | --- |
| Clean scan or only filtered severities | `0` | Prints nothing. |
| Cursor `postToolUse` with findings or engine errors | `0` | `additional_context` JSON on stdout. |
| Cursor `stop` with findings or engine errors | `0` | `followup_message` JSON on stdout. |
| Claude Code or Codex scan with reportable rule findings | `2` | Writes formatted findings to stderr. |
| Claude Code or Codex scan with an engine error, such as a broken rule | `2` | Writes diagnostics to stderr. |
| `stop` continuation (`stop_hook_active` is `true`, or `loop_count` > `0`) | `0` | Exits silently without scanning, limiting automatic stop corrections to one pass per turn. |
| All findings already reported in this session | `0` | Suppresses the repeated report. |
| A later project times out or fails during `post-edit` after a completed project has reportable findings or diagnostics | `2` for Claude Code and Codex, `0` for Cursor | Warns on stderr that the scan is incomplete. Cursor does not show that warning to the agent. Completed results still go through that harness's report. |
| The session lock cannot be acquired | `0` | Warns on stderr and skips the entire report, including completed projects, to avoid duplicate delivery. Finding history stays unchanged. |
| Timeout or failure with no reportable results (invalid payload, missing pack, or configuration error) | `0` | Warns on stderr and lets the agent continue without changing finding history. |

When the harness signals that `stop` is already running after a continuation (`stop_hook_active: true` in Claude Code or Codex, or `loop_count > 0` in Cursor), `stop` exits `0` silently so automatic corrections run at most once per turn. With a session ID, `post-edit` and `stop` share a history per project of the findings they reported. Findings omitted for space remain eligible for later reports. Each successful scan updates only the files it checked. Once a scan of a file confirms that a finding is gone, the hook reports it if it returns. A file outside the changed set keeps its history at `stop`. Outside Antigravity, engine diagnostics skip the history and are always reported. Without a session ID, each scan reports all findings that meet its severity threshold.

For example, take one session where `post-edit` and `stop` use the same severity threshold, and A, B and C are findings in the edited file:

| The file has | The hook reports |
| --- | --- |
| A and B | A and B |
| A, B and C | C |
| A and C, after B is fixed | Nothing |
| A, B and C, after B returns | B |
| A, B and C, at `stop` | Nothing |

A scan records only the findings that meet its threshold. With the defaults, `post-edit` reports errors and `stop` reports warnings, so a warning first appears at `stop`.

Each history holds up to 256 files and 256 findings per file, and rulepack keeps the 128 most recently updated histories, one per session and project. A finding dropped from the history is reported again the next time a scan finds it. The histories and their lock are in `$XDG_CACHE_HOME/rulepack/hook/` (default `~/.cache/rulepack/hook/`), so accounts on a shared host do not affect each other. The hook needs write access to that folder.

## Troubleshooting

Run `rulepack hook doctor` from the project the agent works in. It reads the project and user hook files of each agent below and checks every `rulepack hook` command in them without running any command:

| Agent | Project file | User file |
| --- | --- | --- |
| Claude Code | `.claude/settings.json`, `.claude/settings.local.json` | `~/.claude/settings.json` |
| Codex | `.codex/hooks.json` | `~/.codex/hooks.json` |
| Cursor | `.cursor/hooks.json` | `~/.cursor/hooks.json` |
| Antigravity | `.agents/hooks.json` | `~/.gemini/config/hooks.json` |

The project folder is the Git root, or the current folder outside Git. Each line starts with `PASS`, `FAIL` or `CHECK`:

- `PASS` and `FAIL` are verified. Doctor checks that the project has a `.rulepack.toml` or personal rules, that each hook file parses, that the command's first word resolves on this shell's `PATH`, that `post-edit` and `stop` sit under the right agent event, and that the `post-edit` matcher selects the agent's edit tools. Each failure says how to fix it.
- `CHECK` lines are steps that static configuration cannot verify, such as trusting Codex hooks with `/hooks`, Cursor's delivery through `additional_context` and `followup_message`, or the Antigravity version. Doctor never reports that findings reach the agent. To confirm, make an edit that breaks a check and see that the agent reports it.

Doctor exits `0` when no check fails, `1` when one does, including when no hook file registers `rulepack hook`, and `2` for a usage error. An agent started outside your shell, such as from a desktop app, may use a different `PATH`. If the agent cannot find `rulepack`, use its absolute path in the hook command.

## Personal rules

Put ast-grep rule files in `~/.config/rulepack/lint/rules/` to apply your own preferences in every repo you work in. Hooks scan with them alongside the repo's checks and selected packs, and also run in repos without a `.rulepack.toml`. A project rule with the same ID takes precedence. Personal rules are excluded from `rulepack lint`, pre-commit and CI by default; pass `--personal-rules` to `rulepack lint` to include them when inspecting omitted hook findings.

---
name: review-loop
description: "Use an independent reviewer to improve a change or challenge a consequential proposal. Run one fresh-context reviewer per round, check every finding, apply the smallest fix or push back with evidence, and track outcomes. Use for /review-loop, review loop, loop a reviewer over this change, challenge this decision with an independent reviewer, or when another skill asks for a review loop."
disable-model-invocation: true
license: MIT
metadata:
  adapted-from: "skills/sol-loop in t3dotgg/tstack (https://github.com/t3dotgg/tstack/tree/11e37a74d0a6868c121cd0910ab2b3bd9873b92a/skills/sol-loop). Thanks to Theo Browne for the original."
  upstream-commit: "11e37a74d0a6868c121cd0910ab2b3bd9873b92a"
  upstream-license: "MIT, Copyright (c) 2026 Theo Browne, https://github.com/t3dotgg/tstack/blob/11e37a74d0a6868c121cd0910ab2b3bd9873b92a/LICENSE"
  adapted-from-doubt-driven-development: "skills/doubt-driven-development in addyosmani/agent-skills (https://github.com/addyosmani/agent-skills/tree/8c99fa36d90068c82d547f7c12a9d67a3e95f4ee/skills/doubt-driven-development). Thanks to Addy Osmani for the original."
  upstream-commit-doubt-driven-development: "8c99fa36d90068c82d547f7c12a9d67a3e95f4ee"
  upstream-license-doubt-driven-development: "MIT, Copyright (c) 2025 Addy Osmani, https://github.com/addyosmani/agent-skills/blob/8c99fa36d90068c82d547f7c12a9d67a3e95f4ee/LICENSE"
---

# Review loop

Have an independent reviewer check a change in rounds, and answer each finding with the smallest fix that works. Push back when a finding asks for more than the intent needs. For a read-only report against the repo's rules and the spec, use [diff-review](../diff-review/SKILL.md).

## Budget

- 3 rounds. Extend to 5 only for security, auth, permissions, data loss or concurrency, while a blocker or should finding stays open with evidence, or when the user asks.
- Stop early when a round returns only nits. Declined nits and comment-, doc- or format-only fixes need no new round.
- One reviewer at a time; it starts no subagents.
- Keep a findings log: id, severity, outcome. Record usage only if the tool returns it.

## 1. Scope

1. `git status --short`. Never stash, discard or include unrelated changes. If the change's paths do not separate cleanly from them, stop and ask.
2. `git fetch origin`, then find the base:
   - PR: `gh pr view <n> --json baseRefName,headRefOid`. Check out the branch only with a clean tree, and confirm `HEAD` is the PR head or ahead only by this change. Base: `git merge-base HEAD origin/<baseRefName>`.
   - Local: `git merge-base HEAD origin/<default-branch>`; with no remote, a base the user names, or `HEAD` for uncommitted changes.
3. The change is the base against the working tree in those paths, untracked files included. Use the same diff command every round.
4. Write the intent and what is out of scope in one or two sentences. Run the checks that cover the change, and do not send code the change breaks. Note missing or already failing checks in the brief.
5. Collect the requirements from the linked issue, spec or acceptance criteria, or say there are none and use the user's stated intent.
6. Read sections 3 and 4 of [diff-review](../diff-review/SKILL.md). Collect the standards and simplification guidance for the scoped working-tree diff, and paste them with the review criteria into the brief.

## 2. Start the reviewer

1. **Candidates:** agent types the harness offers (`Agent` types, `ListAgents` sessions, `.claude/agents/` and `~/.claude/agents/` in Claude Code; `Task` types in Cursor) that are read-only or can be restricted to read-only, and other models' CLIs on `PATH` that have a non-interactive read-only mode (check with `command -v`; never run them to probe). Run a CLI with stdin closed (`< /dev/null`): some, such as `codex exec`, otherwise wait for input forever.
2. **Pick without asking**, unless the user named a reviewer: a reviewer from a different model family than the author when one is available, else a fresh-context subagent (`general-purpose` in Claude Code; `Task` with `subagent_type: generalPurpose` and `readonly: true` in Cursor).
3. Use exactly that reviewer and note its name and version. For a CLI, use its `--version` command; for an agent, record the model reported by the harness. Never hardcode a model id.

While a round runs, do not edit the scoped files, poll, or start a second reviewer. On timeout, error or no reply, cancel the round, confirm it stopped, and restart with the findings log.

Round 1 brief (paste everything; the reviewer has no history):

```text
Review only. Do not edit, commit, push, comment on PRs or start subagents.
Repo: <absolute path>  Base: <sha>  Intent: <intent>  Out of scope: <scope>
Requirements: <requirements or "none written">
Standards: <applicable rules with sources and smell baseline>
Simplification: <lean-review signals and behavior-preservation guidance>
Review criteria: <Standards and Spec criteria from diff-review>
Checks: <results>
See: git diff <base> [-- <paths>]; git status --short (read untracked files).
Apply the review criteria. Read the surrounding code for bugs and broken
callers. Flag unnecessary code, tests or guards. Other paths, rare cases,
small performance costs and extra compatibility are nits.
blocker = the intended case is wrong.
should  = a real bug callers will hit or a clear violation of an applicable rule.
nit     = everything else.
Reply:
VERDICT: APPROVE or CHANGES
S1 [blocker|should|nit] <file>:<line> <claim>. Fix: <suggestion>   (stable ids)
```

## 3. Answer the findings

Recheck each finding and its severity yourself; another path, a rare case or a small cost is a nit whatever its label.

- **Agree:** apply the smallest fix, preferring deletion or narrowing over a new lock, cache, helper or option. Add one focused failing-first test when the intent needs it. Verify and apply accepted behavior-preserving simplifications one at a time using section 4 of [lean-review](../lean-review/SKILL.md).
- **Disagree:** say why with evidence (`file:line`, a test, command output).
- **Out of scope or declined nit:** give the reason in one line and list it as a follow-up.

Update the log, rerun the checks, and compare `git diff --shortstat <base>` with the last round; if the diff grew, cut something. Never agree just to end the loop.

## 4. Next round

Run another round only when budget remains and a blocker or should is open, behavior code changed, or the last approval does not cover the current behavior diff. Send a fresh reviewer the round 1 brief, the findings log (`fixed:`, `disagree:`, `declined:` with evidence), the same base diff and what changed, and ask it to review open ids and changed code only, marking each old id `resolved` or `still open: <reason>`.

## 5. Stop

- **Agreed:** APPROVE on the current behavior diff, no blocker or should open, no concern of your own.
- **Stuck:** a finding survives two replies, or the budget ran out. Show both sides in two or three lines each and let the user decide. Running out of budget is not approval.

Do not push during the loop. After approval, push only if the user asked to push, ship or update the PR. When you push to a PR, add to its description: `Reviewed with review-loop: <N> rounds with <reviewer> <version>. Verdict: approved`, so a human reviewer can see which model reviewed the change.

**Report:** rounds, reviewer (and whether it shares the author's model family), what changed, initial and final diff size, fixed and declined findings with reasons, usage if returned, and whether anything was pushed.

## Review a proposed decision

For one consequential decision still open (a module boundary, an ordering assumption the compiler cannot check), skip the diff setup and pick the reviewer as in step 2.

1. Privately write the claim and what happens if it fails. Pick the smallest proposal, excerpt or evidence that can be reviewed alone.
2. Send it with its requirements and any evidence that could refute it, withholding your conclusion and reasoning. Ask for concrete counterexamples with evidence.
3. Clarify requirements if the brief was incomplete. Fix real issues, record accepted trade-offs, and give evidence when dismissing a finding. A focused executable check may settle a behavioral claim.
4. At most three rounds, with a fresh reviewer when the material or its requirements change. Report which claims held and which findings remain open.

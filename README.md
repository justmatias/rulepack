<p align="center">
  <img src="website/public/mark.svg" width="64" height="64" alt="rulepack logo" />
</p>

<h1 align="center">rulepack</h1>

<p align="center">
  <strong>Review once. Enforce the syntax tree.</strong><br>
  Run <a href="https://ast-grep.github.io/">ast-grep</a> checks from shared, versioned rule packs in any repository—on the command line, in pre-commit, in CI, and inside coding agents as they edit.
</p>

<p align="center">
  <a href="https://pypi.org/project/rulepack/"><img alt="PyPI" src="https://img.shields.io/pypi/v/rulepack?color=e4a3b5"></a>
  <a href="https://github.com/justmatias/rulepack/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/justmatias/rulepack/actions/workflows/ci.yml/badge.svg?branch=main"></a>
  <a href="https://github.com/justmatias/rulepack/blob/main/LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-e4a3b5"></a>
</p>

<p align="center">
  <a href="#quick-start">Quick start</a> |
  <a href="#example">Example</a> |
  <a href="#how-it-works">How it works</a> |
  <a href="#trust-model">Trust model</a> |
  <a href="#scope-and-limits">Scope and limits</a> |
  <a href="https://rulepack.vercel.app/">Docs</a> |
  <a href="https://github.com/justmatias/rulepack/blob/main/CHANGELOG.md">Changelog</a>
</p>

> **Try rulepack and help shape it.** If you are tired of repeating the same review comments to coding agents, point rulepack at a pack source or a few of your own ast-grep checks and let it catch them before you see the diff.
>
> If you hit a bug, a rough edge, or a workflow that doesn't fit cleanly, [open an issue](https://github.com/justmatias/rulepack/issues/new/choose) (or ask your coding agent to file one) with a small reproducer.
>
> [Changelog](https://github.com/justmatias/rulepack/blob/main/CHANGELOG.md) | [Contributing](https://github.com/justmatias/rulepack/blob/main/.github/CONTRIBUTING.md) | [Issues](https://github.com/justmatias/rulepack/issues)

---

Agents write more of the code now, and reviewing it often means repeating the same corrections: a naming habit, a test layout, an exception style. Prose rules in Markdown help, but an agent follows them only some of the time. rulepack turns those preferences into static, deterministic [ast-grep](https://ast-grep.github.io/) checks configured in `.rulepack.toml` and pinned in `rulepack.lock`, so a broken rule fails the same way every time and the agent fixes it before you see the diff.

- **Share and pin checks.** Write checks once in a Git repo or local folder with a `packs.toml`, select them in `.rulepack.toml`, and lock each Git source to an exact commit in `rulepack.lock`.
- **Scan deterministically.** `rulepack lint` runs ast-grep rules with zero LLM calls on the CLI, in pre-commit, and in CI—supporting `--changed`, explicit file paths, and JSON output.
- **Catch violations as agents edit.** `rulepack hook post-edit` and `rulepack hook stop` feed findings back to Claude Code, Codex, Cursor, and Antigravity while they work.
- **Validate a pack before publishing.** Run `rulepack packs validate` in the pack source to check its manifest, verify that every exported check has valid and invalid rule-test examples (list untested checks in `private` instead), and run the source's rule tests.

## Quick start

### Let your coding agent set it up

Paste this prompt into Claude Code, Codex, Cursor, or Antigravity:

```text
Set up rulepack in this repository using:
- https://rulepack.vercel.app/quick-starts/cli/
- https://rulepack.vercel.app/quick-starts/agent-hooks/

1. Install rulepack with `uv tool install rulepack` if needed.
2. Run `rulepack init` and configure `.rulepack.toml`
   (ask me which pack source URL or local checks I want).
3. Run `rulepack hook install --harness <your own name>`
   (claude, codex, cursor or antigravity), then verify with
   `rulepack hook doctor` and `rulepack lint`.
```

### Manual setup

1. **Install rulepack** (requires Python 3.12+ and Git; bundles `ast-grep`):

   ```bash
   uv tool install rulepack
   ```

2. **Initialize your repository** from the repo root, then select packs from a source. A source is any Git repo or folder with a `packs.toml`, at a tag, branch, or commit. Replace the source URL, ref, and pack names below with ones from a pack source you trust:

   ```bash
   rulepack init
   # Add [sources.<name>] and packs = ["<name>/<pack>"] to .rulepack.toml
   rulepack packs lock
   ```

   `init` creates `.rulepack.toml` without overwriting existing files. `packs lock` pins each Git source in `rulepack.lock`.

3. **Check the project and commit the setup:**

   ```bash
   rulepack lint
   git add .rulepack.toml rulepack.lock
   git commit -m "ci: run rulepack checks"
   ```

### Agent hooks

To show findings to a coding agent while it works, run `rulepack hook install --harness claude` (or `codex`, `cursor`, `antigravity`). It wires `rulepack hook post-edit` and `rulepack hook stop` into your agent's hook config (`.claude/settings.json` for Claude Code, `.codex/hooks.json` for Codex, `.cursor/hooks.json` for Cursor, or Antigravity's hooks file). By default, `post-edit` reports `error` findings and `stop` reports `error` and `warning`; add `--min-severity hint` to the hook command in the settings file for full feedback. Run `rulepack hook doctor` to check the setup, and `rulepack hook uninstall --harness claude` to remove the hooks.

Personal ast-grep rules in `~/.config/rulepack/lint/rules/` run automatically in agent hooks across every repo, even without a `.rulepack.toml`, while project rules with the same ID take precedence. See [Agent hooks](https://rulepack.vercel.app/learn/agent-hooks/) and the [Agent hooks quick start](https://rulepack.vercel.app/quick-starts/agent-hooks/) for copy-paste configs, per-agent response formats, and hook behavior.

<details>
<summary>Other install and setup methods (uvx, pip, repo-only checks)</summary>

**Run without installing:**

```bash
uvx rulepack lint
```

**Install with pip:**

```bash
pip install rulepack
```

**Repo-only checks (no shared source yet):**

```bash
rulepack init --local-checks
```

This creates `lint/rules/` for checks that only this repository needs. See [Write checks for your repo](https://rulepack.vercel.app/guides/write-local-checks/) or [Write and publish a pack](https://rulepack.vercel.app/guides/publish-a-pack/).

</details>

## Example

A repository can combine shared packs with repo-local checks in `.rulepack.toml`:

```toml
packs = ["team/python-core"]

[sources.team]
git = "https://github.com/your-org/rules"
ref = "v1.0.0"
```

A repo-local check in `lint/rules/no-print.yml` forbids `print()` calls and explains what to use instead:

```yaml
id: no-print
language: python
severity: error
message: Use logging instead of print.
note: Replace print() with logger.info() or logger.debug().
rule:
  pattern: print($$$ARGS)
```

An edit in `app.py` calls `print()`:

```python
def start() -> None:
    print("server ready")
```

`rulepack lint` reports the violation, shows the rule note, and exits non-zero:

```console
$ rulepack lint
lint: running scan
error[no-print]: Use logging instead of print.
  ┌─ app.py:2:5
  │
2 │     print("server ready")
  │     ^^^^^^^^^^^^^^^^^^^^^
  │
  = Replace print() with logger.info() or logger.debug().

Error: 1 error(s) found in code.
Help: Scan succeeded and found error level diagnostics in the codebase.
lint: scan FAILED
$ echo $?
1
```

<details>
<summary>What an agent sees after editing (<code>rulepack hook post-edit</code>)</summary>

```console
$ rulepack hook post-edit
app.py:2 no-print: Use logging instead of print.
$ echo $?
2
```

Claude Code and Codex pass stderr back to the model when a hook exits `2`, so the agent fixes the violation before you review the diff. Cursor and Antigravity use their own JSON response fields; see [Agent hooks](https://rulepack.vercel.app/learn/agent-hooks/).

</details>

`rulepack lint` never edits `rulepack.lock` and fails if a source is unlocked or mismatched. See [Trust model](#trust-model).

## How it works

The day-to-day workflow is three commands:

1. **Configure and lock:** `.rulepack.toml` declares sources, selected `<source>/<pack>` packs, overrides, and optional local checks; `rulepack packs lock` pins every Git source to its exact commit in `rulepack.lock`.
2. **Scan everywhere:** `rulepack lint` resolves the active rule set from cached pack commits and local rules, then runs `ast-grep scan`—locally, in pre-commit, in CI, or via agent hooks.
3. **Upgrade packs.** `rulepack packs upgrade` moves branch and version-tag sources forward and prints the pin changes (`--dry-run` writes nothing). If any selected pack fails to build, it saves nothing.

### Rule layers

rulepack layers repo-local checks, pack overrides, selected packs, and optional personal rules on top of `ast-grep`:

```text
┌────────────────────────────────────────────────────────────────────────────┐
│  Repo-local checks   lint/rules/                                           │
│  Repo-specific ast-grep rules; replaces a pack check with the same ID      │
└────────────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────────┐
│  Pack overrides   .rulepack.toml [pack_overrides]                          │
│  Disable specific pack check IDs or adjust their severity                  │
└────────────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────────┐
│  Selected packs   <source>/<pack> via rulepack.lock or local path source   │
│  Versioned, pinned rule packs fetched into the local source cache          │
└────────────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────────┐
│  Personal rules   ~/.config/rulepack/lint/rules/                           │
│  Automatic in agent hooks; on demand with rulepack lint --personal-rules   │
│  Active project rules with the same ID take precedence                     │
└────────────────────────────────────────────────────────────────────────────┘
┌────────────────────────────────────────────────────────────────────────────┐
│  Engine   ast-grep (bundled via ast-grep-cli)                              │
│  Deterministic AST scanning and JSON output                                │
└────────────────────────────────────────────────────────────────────────────┘
```

| Concept | Files / Syntax | Role |
| --- | --- | --- |
| **Check** | `lint/rules/*.yml` | An ast-grep YAML rule with an `id` that matches a code pattern and reports a diagnostic. |
| **Rule test** | `lint/rule-tests/*.yml` | A YAML test file listing `valid` and `invalid` snippets for a check's `id`. |
| **Pack** | `packs.toml` (`[packs.<name>]`) | A named list of check IDs published by a source. |
| **Source** | `.rulepack.toml` (`[sources.<name>]`) | A Git repository (`git` + `ref`) or local folder (`path`) that publishes packs. |
| **Lock** | `rulepack.lock` | Pins each Git source to the exact commit SHA its `ref` resolved to. |
| **Hook** | `rulepack hook post-edit` / `stop` | Scans edited or changed files for coding agents; format and exit codes depend on the agent harness. |

Run `rulepack config --rules` to inspect every resolved rule, its origin, locked commit, and effective severity. See the [Reference](https://rulepack.vercel.app/reference/) for every command, flag, and config key.

## Trust model

- **Pinned commits.** Every Git source is locked to an exact commit SHA in `rulepack.lock`. `rulepack lint` never writes the lockfile and fails with exit code `2` if a selected Git source is missing from it or its `git` or `ref` differs from `.rulepack.toml`.
- **Atomic cache and offline scans.** Locked commits are extracted to `$XDG_CACHE_HOME/rulepack/sources/` (default `~/.cache/rulepack/sources/`) via a temporary folder and rename, so interrupted or parallel fetches leave nothing partial. Once cached, `rulepack lint` needs no network. The checks read from a locked commit are cached in `$XDG_CACHE_HOME/rulepack/catalogs/`.
- **Fail-closed lint, fail-open hooks.** `rulepack lint` fails on findings at every enabled severity (`error`, `warning`, `info`, `hint`) and on ast-grep engine errors. Agent hooks filter by `--min-severity` (defaults above), then report through each agent's harness—Claude Code and Codex exit `2` on reported findings or engine errors. A fixed 10-second hook budget or a setup error warns and exits `0` so the agent is not blocked. Keep the agent's hook timeout above 10 seconds.
- **Real enforcement happens in CI and review.** An agent with shell access can skip local hooks or edit `.rulepack.toml`. Run `rulepack lint` in CI, and review changes to `.rulepack.toml`, `rulepack.lock`, and your checks directory.

## Scope and limits

rulepack enforces only what ast-grep can express and statically scan:

- **Static AST patterns only.** Checks match syntax trees. rulepack does not run test suites, type checkers, or cross-file dataflow analysis.
- **Does not enforce prose.** Prose guidelines that cannot be expressed as an ast-grep rule still belong in documentation and code review.
- **Respects ast-grep ignore files.** Files skipped by `.gitignore` or `.ignore` are not scanned—and an ignored local rule file will not override a pack check.
- **Path sources are not locked.** Local `path = "..."` sources always read from disk and are never recorded in `rulepack.lock`.
- **Personal rules stay local.** Rules in `~/.config/rulepack/lint/rules/` run automatically only in agent hooks. Include them on demand with `rulepack lint --personal-rules`; pre-commit and CI do not load them unless you pass that flag.

## Language support

rulepack runs on [ast-grep](https://ast-grep.github.io/) (bundled via `ast-grep-cli`), so it supports every language ast-grep supports out of the box—including **Python**, **TypeScript / JavaScript**, **Rust**, **Go**, **C / C++**, **Java**, **Kotlin**, **Swift**, **C#**, **Ruby**, **Bash**, **HTML**, **CSS**, **YAML**, and **JSON**—plus `customLanguages` when configured in `lint/sgconfig.yml`.

Targeted scans (`--changed`, explicit file paths, and agent hooks) keep only files that at least one loaded rule applies to, as ast-grep decides, so a Markdown edit does not start the scan when every active rule is for another language.

## Documentation

- **Quick starts:** [CLI](https://rulepack.vercel.app/quick-starts/cli/) · [Agent hooks](https://rulepack.vercel.app/quick-starts/agent-hooks/) · [CI & pre-commit](https://rulepack.vercel.app/quick-starts/ci/)
- **Learn:** [Why rulepack](https://rulepack.vercel.app/learn/why-rulepack/) · [Checks & rule tests](https://rulepack.vercel.app/learn/checks-and-tests/) · [Packs, sources & locks](https://rulepack.vercel.app/learn/packs-and-sources/) · [Scanning & overrides](https://rulepack.vercel.app/learn/scanning-and-overrides/) · [Agent hooks](https://rulepack.vercel.app/learn/agent-hooks/)
- **Guides:** [Write local checks](https://rulepack.vercel.app/guides/write-local-checks/) · [Publish a pack](https://rulepack.vercel.app/guides/publish-a-pack/) · [pre-commit](https://rulepack.vercel.app/guides/run-in-pre-commit/) · [GitHub Actions](https://rulepack.vercel.app/guides/run-in-github-actions/)
- **Reference & history:** [CLI and config reference](https://rulepack.vercel.app/reference/) · [Glossary](https://github.com/justmatias/rulepack/blob/main/GLOSSARY.md) · [Changelog](https://github.com/justmatias/rulepack/blob/main/CHANGELOG.md)

## Contributing

Bug reports, ideas, and pull requests are welcome. [CONTRIBUTING.md](https://github.com/justmatias/rulepack/blob/main/.github/CONTRIBUTING.md) covers setup, the checks to run, and how a pull request title decides the release. Report security problems privately as [SECURITY.md](https://github.com/justmatias/rulepack/blob/main/.github/SECURITY.md) describes, and follow the [Code of Conduct](https://github.com/justmatias/rulepack/blob/main/.github/CODE_OF_CONDUCT.md).

## License

MIT. See [LICENSE](https://github.com/justmatias/rulepack/blob/main/LICENSE).

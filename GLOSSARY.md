# Glossary

Every term below has one meaning across the rulepack documentation. Use the exact spelling and casing shown here.

- **Agent hook**: A command (`rulepack hook post-edit` or `rulepack hook stop`) wired into a coding agent so it receives deterministic check findings during a session.
- **Check**: An ast-grep rule stored as a YAML file with a unique `id` that matches a syntax pattern and reports a message.
- **Harness**: A coding agent that runs hooks (Claude Code, Codex, Cursor or Antigravity), chosen with `--harness`.
- **Lock**: `rulepack.lock`, the file that pins each git source to the exact commit its `ref` resolved to.
- **Override**: A `[pack_overrides]` entry in `.rulepack.toml` that disables a pack check or changes its severity without leaving the pack.
- **Pack**: A named list of checks, such as `python-core`, declared in a source's `packs.toml`.
- **Personal rule**: An ast-grep check stored in `~/.config/rulepack/lint/rules/` that applies to your own agent hook sessions across repositories.
- **Rule test**: A YAML file listing code a check must accept (`valid`) and code it must report (`invalid`).
- **Scan**: One execution of `ast-grep scan` over selected files using the repo's local checks and selected packs.
- **Session attribution**: Intersecting hook scan findings with uncommitted line ranges relative to `HEAD` plus untracked files so hooks report only issues introduced in the current session.
- **Source**: A git repository or local directory with a `packs.toml` manifest that publishes packs.

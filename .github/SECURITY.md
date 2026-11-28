# Security policy

## Supported versions

Only the latest release gets security fixes. rulepack is in `0.x`, so a fix ships as a new release, not a backport.

## Reporting a vulnerability

Don't open a public issue. Report it privately through [GitHub's vulnerability reporting](https://github.com/justmatias/rulepack/security/advisories/new), with:

- what an attacker can do, and under which conditions;
- the steps, or a minimal repository, that reproduce it;
- the rulepack version (`rulepack --version`) and your platform.

You'll get a reply within 7 days. Once a fix is released, the advisory is published with credit to you, unless you'd rather stay anonymous.

## Scope

rulepack runs ast-grep and lint-imports on the repository it's pointed at, fetches the pack sources its config names, and its agent hooks read payloads from Claude Code, Codex and Cursor. Reports about how it handles untrusted repository content, configuration, pack sources or hook payloads are in scope. Vulnerabilities in ast-grep or import-linter themselves belong with those projects.

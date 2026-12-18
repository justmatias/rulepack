# Dynamic imports: coverage evaluation

Tracked by #525. Scanned `rulepack/` and `tests/` for `__import__` and
`importlib.import_module`, including aliased forms.

## Actual uses

| Location | Target | Kind |
|---|---|---|
| `rulepack/cli/dispatcher.py:30` | `COMMANDS["version"]` | non-literal (mapping lookup) |
| `rulepack/cli/dispatcher.py:50` | `COMMANDS[parsed.command]` | non-literal (mapping lookup) |
| `rulepack/cli/commands/version.py:11` | `"importlib.metadata"` | literal, standard library |

No `__import__` call and no aliased `import_module` exist in the tree.

## What a diagnostic could see

A rule can only reason about a literal constant target. Here that is:

- the one standard-library import in `version.py`, which must stay allowed;
- nothing else - the dispatcher targets are mapping lookups, which a static
  rule cannot resolve without duplicating the dependency graph (explicitly out
  of scope in the issue).

A prototype rule matching `importlib.import_module("$TARGET")` with a constant
string, flagging only targets that start with `rulepack.`, would report zero
findings on this tree: zero false positives today, but also zero true
positives. Fixtures for the allowed case (stdlib, external plugin) and the
forbidden case (a literal internal target crossing a layer) are easy, but the
measured exposure does not justify shipping it yet.

## Decision

Do not add the rule to this repository now. The static dependency graph
(Import Linter) already covers ordinary imports, and the only dynamic imports
here are a standard-library one and two mapping lookups. If the diagnostic is
wanted later, it belongs in an mstack pack so other projects benefit, not in
rulepack's own `lint/`.

A cheaper guard for the dispatcher bypass: a test that every value in
`COMMANDS` is an importable module and that each command name resolves back to
its own module. That pins the mapping without a parser rule.

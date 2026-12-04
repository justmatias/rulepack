# Round-trip YAML editing for pre-commit configs

**Recommendation for [#107](https://github.com/justmatias/rulepack/issues/107)**.
Decline whole-file round-trip editing for `rulepack init --pre-commit`.
It supports flow-style lists and simplifies the append code, but it rewrites
existing lines in valid configs that init currently edits in place. It would
also add a runtime dependency alongside PyYAML, which is used elsewhere.

## Experiment

On Rulepack 0.22.0 at `1c9b3d8`, replace only `append_pre_commit_entry` and its
insertion helpers in a scratch checkout. With ruamel.yaml 0.19.1, load the
config with `YAML()`, enable `preserve_quotes`, and set
`indent(mapping=2, sequence=4, offset=2)` to match the existing test fixture.
Require a mapping with a `repos` list, extend that list with the packaged
template parsed by a separate `YAML()` instance, and dump to `StringIO`.
Translate `YAMLError` into `InitError` before any files are written.

Run `uv run --locked --with ruamel.yaml==0.19.1 pytest -q tests/rulepack/init`
in the scratch checkout. The prototype passed 23 of 24 tests, including the
existing text-prefix assertion. The repeated-`repos` test failed because
the diagnostic changed from “could not append” to “not valid YAML”.
The CLI matrix confirmed the same exit status (2) and unchanged file.

Run `rulepack init --yes --pre-commit` on copies of each input and compare
the resulting files and exit statuses. On successful edits, PyYAML read back
the original repository list followed by the packaged entry. Running init
again reported “nothing to write” and left the file byte-for-byte identical.
Every rejected input stayed byte-for-byte identical and no
`.rulepack.toml` was written.

| Input | Current init | Round-trip prototype |
| --- | --- | --- |
| Commented fixture with `default_stages: [pre-commit]` | Inserts the hook before the blank line | Preserves the comment and setting, inserts the hook after the blank line |
| Indentless `repos` list | Matches the original indentation | Reindents existing entries by two spaces |
| Four-space repository indentation and nested hooks | Matches the original indentation | Reindents the original repo and hooks, preserves the quoted name |
| Named anchor and sequence alias | Preserves both | Preserves both |
| Inline `repos: [{repo: local, hooks: []}]` | Rejects | Extends the inline list and wraps it over two lines |
| Empty `repos: []` | Rejects | Expands to a block list |
| Duplicate `repos` | Rejects | Rejects during load |
| Duplicate `fail_fast` (true then false) | Appends and preserves both lines | Rejects during load |
| Malformed YAML (unclosed flow list) | Rejects | Rejects during load |

For example, the prototype changed existing lines in the indentless case
before adding the packaged repository.

```diff
 repos:
-- repo: local
-  hooks: []
+  - repo: local
+    hooks: []
+  - repo: https://github.com/justmatias/rulepack
+    rev: v0.22.0
+    hooks:
+      - id: rulepack-lint
+      - id: rulepack-rules
```

A fixed indentation setting cannot preserve both the indentless input and
the two-space fixture. Allowing duplicate keys does not restore compatibility
either. With `allow_duplicate_keys=True`, the prototype kept the first
`repos` value, while PyYAML reads the last. See the upstream
[indentation details](https://yaml.dev/doc/ruamel.yaml/detail/#indentation-of-block-sequences)
and [duplicate-key behavior](https://yaml.dev/doc/ruamel.yaml/api/#duplicate-keys).

## What adoption would remove

The prototype removed 51 lines and added 14 in `rulepack/init/command.py`.
A migration could retire `ReposInsertionPoint`, the indentation and boundary
regexes, `find_repos_insertion_point`, and the current before/after check
for a misplaced textual insertion. The existing repeated-`repos` diagnostic
assertion could change if the new error wording were accepted. The tests for
text preservation, malformed input, repeated keys, and repeated init still
cover user-visible behavior and should stay.

Rulepack would still own validation of the top-level `repos` shape, the
duplicate-key policy, and how it detects an already-installed repository.
The prototype reused the existing URL substring check, so a URL in a comment
can still trigger a skip. A future migration would also need to verify emitted
configs with pre-commit's loader, including YAML 1.1-style scalars, and check
that a failed load, validation, or dump leaves the config untouched.

# Evaluate TOMLKit for Poe task merges

**Defer adoption.** Rulepack already depends on TOMLKit, but copying parsed
tables drops template comments and can change which section a user's comment
appears to describe. The current append keeps the existing text ahead of the
new task blocks. Keep the inline-table error until there is a reason to support
that layout and a way to retain the template guidance.

## Prototype

The probe used TOMLKit 0.15.3 from `uv.lock`. For each target, it parsed the
existing file and the rendered `poe-tasks.toml` template. It descended to
`tool.poe.tasks` in `pyproject.toml` and `tasks` in `poe_tasks.toml`, creating
missing tables with `setdefault(key, tomlkit.table())`. The merge used the
parsed task objects directly. [TOMLKit quickstart](https://tomlkit.readthedocs.io/en/latest/quickstart/)

```python
for name, task in defaults.items():
    if name not in tasks:
        tasks[name] = task
updated = document.as_string()
```

For both files, the probe compared the complete input and output with a unified
diff for the absent, ordinary and inline cases. It used `tomllib` to check that
those outputs contained the original values plus only the missing defaults.
The reverse partial and interleaved cases checked comment placement. Every
successful case produced identical UTF-8 bytes on the second merge.

| Starting state | Changes in both files |
| --- | --- |
| No Poe tasks | Added both defaults after an unrelated section. Kept the second task's guidance and dropped the template's opening comment. |
| Custom `lint-rules` and an unrelated task | Kept both task definitions, the user's comments and the unrelated section in the ordinary fixture. Inserted `lint-rules-changed` ahead of that section without its two template comments. |
| Custom `lint-rules-changed` | Kept the custom task and added `lint-rules` with the template comments that describe the already-defined task. |
| Inline `tasks = { ... }` with one custom task and one unrelated task | Direct insertion raised `ValueError`. Inserting a new `tomlkit.inline_table()` populated with `task.unwrap()` kept both tasks and the user's line comment. It changed spacing at the closing brace and lost the template guidance. |

Moving the guidance below each template header made it travel with the task
in the regular-table case. In an interleaved file with a Poe task, an unrelated
section and another Poe task, the merge still inserted the new table between
the user's comment and its intended section. The same placement occurred with
`[tasks.lint-rules-changed]` in the standalone file.

```diff
 # belongs to other
+
+[tool.poe.tasks.lint-rules-changed]
+# Only the files changed against the base branch; warnings fail too.
+# Add --base-ref REF to change the base, or --staged to scan the staged files.
+help = "Run the rulepack checks on the files changed against the base branch"
+cmd = "rulepack lint --changed"
 [other]
 value = 1
```

There is also a serializer limitation independent of the merge. In a separate
round trip, TOMLKit moved a subtable of an array of tables across an unrelated
section. The parsed values stayed equal.
[TOMLKit 0.15.3 README](https://github.com/python-poetry/tomlkit/blob/0.15.3/README.md)

Poe 0.49.0 listed a nested inline task with `cmd` and `help` in `--help` for
both file formats. Supporting that syntax in Rulepack would be a CLI behavior
change. Today an inline task table that needs an addition produces exit code 2
and leaves the file intact. Inline support alone does not justify the comment
handling and output checks the prototype would need.
[Poe standalone configuration](https://poethepoet.natn.io/guides/without_poetry.html#usage-without-pyproject-toml)

## What a replacement could remove

A structured merge could remove `POE_TASK_HEADER`, `split_poe_task_blocks`,
the append separator logic and the validation specific to concatenating text.
That saves roughly 20 lines of text handling. A preserve-or-fallback approach
would still need the append path and a way to verify comment placement, so the
shorter prototype does not establish a smaller production implementation.
Block-splitting and append-format assertions could go once full-file
compatibility checks cover their guarantees. The current tests exercise the
CLI and have no direct test of the splitter.

Rulepack would still own target selection, invalid input diagnostics and
no-write behavior, avoiding overwrites of user tasks, and valid output Poe can
load. A replacement should compare complete files for both targets and both
directions of a partial merge. Include interleaved sections, comments and line
endings, and check a second run byte for byte. Retain the inline error test
until inline support is an explicit behavior change with its own coverage.

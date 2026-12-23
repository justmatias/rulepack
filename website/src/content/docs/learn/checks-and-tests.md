---
title: "Checks and rule tests"
description: "Understand how ast-grep checks match syntax trees and how rule tests verify them."
---

## The problem

Searching code with plain text or regular expressions breaks on formatting, comments, and nested syntax. Writing a custom compiler plugin for every team convention is too slow to maintain.

## Check

A **check** is an [ast-grep rule](https://ast-grep.github.io/guide/rule-config.html) stored as a YAML file with a unique `id`. Because ast-grep parses code into an Abstract Syntax Tree (AST), a check matches structure rather than raw characters.

```yaml
id: no-bare-except
language: Python
severity: error
message: Name the exception type you expect (except ValueError:) instead of a bare except
note: |
  A bare except also catches KeyboardInterrupt and SystemExit,
  and hides bugs that should propagate.
rule:
  kind: except_clause
  not:
    has:
      field: value
      regex: "."
```

Rule IDs must be non-empty YAML strings. Quote numeric or boolean-looking IDs such as `"0123"` or `"false"` so YAML parses them as strings.

## Rule test

A **rule test** is a YAML file with the same `id` that lists code the check must accept (`valid`) and code it must reject (`invalid`).

```yaml
id: no-bare-except
valid:
  - |
    try:
        load()
    except ValueError:
        pass
invalid:
  - |
    try:
        load()
    except:
        pass
```

Run your repository's rule tests with [`rulepack test`](/reference/#rulepack-test). In a pack source, [`rulepack packs validate`](/reference/#rulepack-packs-validate) also confirms every exported check has both `valid` and `invalid` examples.

## Local layout

A repository keeps its own checks in `lint/` next to `.rulepack.toml`:

```text
lint/
├── rules/          # one check per YAML file
└── rule-tests/     # rule tests matching each check ID
```

A local check replaces a pack check with the same `id`, unless ast-grep skips the local file through an ignore file.

<details>
<summary>Aside: Custom ast-grep configuration (<code>lint/sgconfig.yml</code>)</summary>

Add `lint/sgconfig.yml` only when you need ast-grep features beyond the conventional layout, such as `utilDirs`, `customLanguages`, or extra rule folders. When `lint/sgconfig.yml` exists, rulepack uses it instead of the default layout. See [Configuration reference](/reference/#configuration).

</details>

## What this unlocks

Once you have checks and rule tests, you can group them into reusable [Packs, sources, and locks](/learn/packs-and-sources/), or follow [Write checks for your repo](/guides/write-local-checks/).

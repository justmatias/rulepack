# Configuration

Select packs in the `packs` list in `.rulepack.toml`. Each entry uses the form `<source>/<pack>` and must refer to a source declared in the same config. Run `rulepack packs list` to see the available names. See [Getting started](index.md#choose-packs-and-run-lint) for a complete example.

[Pack sources and the lockfile](packs.md) explains how to declare sources and update their pins. The [configuration reference](reference.md#configuration) lists all settings.

## Override a check

Turn one off or change its severity without leaving the pack:

```toml
[pack_overrides]
disable = ["no-module-docstring"]
severity = { no-sleep-in-tests = "warning" }
```

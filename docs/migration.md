# Migrate from mstack v6

rulepack replaces mstack v6's `mstack lint` and its bundled packs. mstack now publishes those packs as a source.

1. Rename `.mstack.toml` to `.rulepack.toml` (or copy it, if you keep mstack v6 hooks, as described below). rulepack ignores `.mstack.toml`.
2. Prefix each pack with its source, and declare the source. A v6 selection such as `packs = ["python-core", "testing"]` becomes:

   ```toml
   packs = ["mstack/python-core", "mstack/testing"]

   [sources.mstack]
   git = "https://github.com/justmatias/mstack"
   ref = "v8.1.0"
   ```

   mstack's `git` pack held prose only and has no checks, so drop it.
3. Keep `[scan]`, `[hooks]`, `[changed]` and `[pack_overrides]`. Replace `sgconfig` with `checks_dir`, the folder that holds `rules/` and `rule-tests/` (`checks_dir = "lint-rules"` if the repo kept mstack's default path, because rulepack's default is `lint`), and delete that folder's `sgconfig.yml` unless it sets more than `ruleDirs: [rules]` and `testConfigs: [{testDir: rule-tests}]`. Delete the keys rulepack does not read (`rules_dir`, `importlinter`, `pre_commit_config`, `[domain_check]` and `[commits]`): unknown keys are an error.
4. Run `rulepack packs lock`, then `rulepack lint`, and commit the config and `rulepack.lock`.
5. In `.pre-commit-config.yaml`, replace `mstack-lint` and `mstack-rules` with `rulepack-lint` and `rulepack-rules` from the [pre-commit configuration](init.md#run-on-every-commit-with-pre-commit). For `mstack-imports`, use import-linter's own pre-commit hook, which needs the project importable in the hook's environment. `mstack-exceptions`, `mstack-domain-check` and `mstack-commit-msg` have no rulepack counterpart: drop them, or keep them from mstack v6 together with a `.mstack.toml` that holds their settings (such as `[commits]` and `[domain_check]`).

# CHANGELOG

<!-- version list -->

## v0.59.8 (2027-01-02)

### Bug Fixes

- **lint**: Fail when --changed has no base to compare with
  ([#954](https://github.com/justmatias/rulepack/pull/954),
  [`ee81784`](https://github.com/justmatias/rulepack/commit/ee81784895034f21181e3d575c6a14f6187c3990))


## v0.59.7 (2027-01-02)

### Bug Fixes

- **cli**: Report each failure once and exit 2 without ast-grep
  ([#950](https://github.com/justmatias/rulepack/pull/950),
  [`87ba003`](https://github.com/justmatias/rulepack/commit/87ba0035c2f08c20bc23391cd6d9d0cb306c40a2))

- **hook**: Name the Git command when a hook runs out of time
  ([#952](https://github.com/justmatias/rulepack/pull/952),
  [`658665c`](https://github.com/justmatias/rulepack/commit/658665c6897d5f253ede62f2fc34fec4793c32aa))

### Testing

- **lint**: Cover text runs without a scan and engine errors
  ([#951](https://github.com/justmatias/rulepack/pull/951),
  [`99547ac`](https://github.com/justmatias/rulepack/commit/99547ac6791473a9456cce6b5def206f240e027b))


## v0.59.6 (2027-01-01)

### Bug Fixes

- **vcs**: Time out before starting git when no time is left
  ([#949](https://github.com/justmatias/rulepack/pull/949),
  [`789d165`](https://github.com/justmatias/rulepack/commit/789d165b52d2b536e55cda7f7c070fa747ab3011))


## v0.59.5 (2027-01-01)

### Bug Fixes

- **packs**: Make upgrade write the lock that packs lock would
  ([#947](https://github.com/justmatias/rulepack/pull/947),
  [`f0c5268`](https://github.com/justmatias/rulepack/commit/f0c5268d99c90d275c4ed09f639135c52b55bf55))


## v0.59.4 (2027-01-01)

### Bug Fixes

- **hook**: Deliver findings when a session history save fails
  ([#944](https://github.com/justmatias/rulepack/pull/944),
  [`be4ea02`](https://github.com/justmatias/rulepack/commit/be4ea025b9b388a9307190bef46ac79c0a071b3b))

- **rules**: Run the personal rule when the pack check with its ID is off
  ([#946](https://github.com/justmatias/rulepack/pull/946),
  [`299f09a`](https://github.com/justmatias/rulepack/commit/299f09af982a955196a88123285d53a2488a909d))


## v0.59.3 (2026-12-31)

### Bug Fixes

- **hook**: Skip the stop scan outside a Git repository
  ([#945](https://github.com/justmatias/rulepack/pull/945),
  [`9cf81d7`](https://github.com/justmatias/rulepack/commit/9cf81d7dfe50010b9e63b7acbe10991c0cbcc6ba))

### Refactoring

- **core**: Give the rule engine one fact about added rules
  ([#941](https://github.com/justmatias/rulepack/pull/941),
  [`a161e77`](https://github.com/justmatias/rulepack/commit/a161e7777206aad19fe06a893611ec5dd3ff924f))

- **core**: Label each hook file once when it is parsed
  ([#936](https://github.com/justmatias/rulepack/pull/936),
  [`57949d1`](https://github.com/justmatias/rulepack/commit/57949d1ebccc15b6024417159bdb0255d1d59587))

- **core**: Move the hook file scope split onto HarnessSetup
  ([#934](https://github.com/justmatias/rulepack/pull/934),
  [`695b534`](https://github.com/justmatias/rulepack/commit/695b5343438f9cf08dd31c273fa114779d71cb44))

- **core**: Share project and hook file lookup with test fakes
  ([#934](https://github.com/justmatias/rulepack/pull/934),
  [`695b534`](https://github.com/justmatias/rulepack/commit/695b5343438f9cf08dd31c273fa114779d71cb44))

- **core**: Share the config search between both project stores
  ([#934](https://github.com/justmatias/rulepack/pull/934),
  [`695b534`](https://github.com/justmatias/rulepack/commit/695b5343438f9cf08dd31c273fa114779d71cb44))

- **hook**: Inline the config lookup in the hook runner
  ([#945](https://github.com/justmatias/rulepack/pull/945),
  [`9cf81d7`](https://github.com/justmatias/rulepack/commit/9cf81d7dfe50010b9e63b7acbe10991c0cbcc6ba))

- **hook**: Narrow scan results and reuse lint's line filter
  ([#942](https://github.com/justmatias/rulepack/pull/942),
  [`bb1b99b`](https://github.com/justmatias/rulepack/commit/bb1b99b0913b803ca7f358ac3bd5a611b181e51d))

- **hook**: Reuse lint's changed-line filter
  ([#942](https://github.com/justmatias/rulepack/pull/942),
  [`bb1b99b`](https://github.com/justmatias/rulepack/commit/bb1b99b0913b803ca7f358ac3bd5a611b181e51d))

- **lint**: Give each scan mode its own step type
  ([#942](https://github.com/justmatias/rulepack/pull/942),
  [`bb1b99b`](https://github.com/justmatias/rulepack/commit/bb1b99b0913b803ca7f358ac3bd5a611b181e51d))

### Testing

- Assert specific outcomes where checks were too loose
  ([#929](https://github.com/justmatias/rulepack/pull/929),
  [`d4850ce`](https://github.com/justmatias/rulepack/commit/d4850ce2e5cc3dbddee70bdcd9b878f7029b6d77))

- Assert state before and after in vcs and session tests
  ([#940](https://github.com/justmatias/rulepack/pull/940),
  [`bde3a27`](https://github.com/justmatias/rulepack/commit/bde3a270b86a34fd142a5d5c405d2697f40adc5e))

- Build personal rules from parsed YAML ([#931](https://github.com/justmatias/rulepack/pull/931),
  [`8686f0c`](https://github.com/justmatias/rulepack/commit/8686f0cadc3bdfdaec543b6ad889647bae55a5de))

- Check one outcome per test ([#937](https://github.com/justmatias/rulepack/pull/937),
  [`b4c0541`](https://github.com/justmatias/rulepack/commit/b4c0541835e27716aabab425f9c27cdf72c703f4))

- Check one outcome per test ([#940](https://github.com/justmatias/rulepack/pull/940),
  [`bde3a27`](https://github.com/justmatias/rulepack/commit/bde3a270b86a34fd142a5d5c405d2697f40adc5e))

- Check one outcome per test ([#939](https://github.com/justmatias/rulepack/pull/939),
  [`6112b7a`](https://github.com/justmatias/rulepack/commit/6112b7aee38a8feee554126c6a9b003ee08e5d35))

- Copy git templates through one helper ([#931](https://github.com/justmatias/rulepack/pull/931),
  [`8686f0c`](https://github.com/justmatias/rulepack/commit/8686f0cadc3bdfdaec543b6ad889647bae55a5de))

- Move sgconfig cases to the engine tests and share scan setup
  ([#938](https://github.com/justmatias/rulepack/pull/938),
  [`b35b4a2`](https://github.com/justmatias/rulepack/commit/b35b4a21608e02194f842401bc290ccb79904b97))

- Move TOML schema cases from e2e to the storage tests
  ([#939](https://github.com/justmatias/rulepack/pull/939),
  [`6112b7a`](https://github.com/justmatias/rulepack/commit/6112b7aee38a8feee554126c6a9b003ee08e5d35))

- Share the git redirect, hook file and command setup
  ([#932](https://github.com/justmatias/rulepack/pull/932),
  [`75a992e`](https://github.com/justmatias/rulepack/commit/75a992e05aedfbad30a6b711bd6d918c1a780d4b))

- Share the symlink, git template and user rule setup
  ([#931](https://github.com/justmatias/rulepack/pull/931),
  [`8686f0c`](https://github.com/justmatias/rulepack/commit/8686f0cadc3bdfdaec543b6ad889647bae55a5de))

- Share the symlink-or-skip setup ([#931](https://github.com/justmatias/rulepack/pull/931),
  [`8686f0c`](https://github.com/justmatias/rulepack/commit/8686f0cadc3bdfdaec543b6ad889647bae55a5de))

- Snapshot hook doctor reports and pin lint finding locations
  ([#930](https://github.com/justmatias/rulepack/pull/930),
  [`5c4f097`](https://github.com/justmatias/rulepack/commit/5c4f097f8d4ebf15370d19e06d19137f3ee8a4fc))

- Unify e2e tiers, mark property tests and scope fixtures
  ([#925](https://github.com/justmatias/rulepack/pull/925),
  [`2cd5622`](https://github.com/justmatias/rulepack/commit/2cd562277864f0573c4bfd9512e3b8016ecb0f94))

- **core**: Align fake adapters with real contracts and address review
  ([#928](https://github.com/justmatias/rulepack/pull/928),
  [`315a173`](https://github.com/justmatias/rulepack/commit/315a173ef8857b17aae913393b957142180ecb79))

- **core**: Inline pack_checks in planning tests to satisfy pylint
  ([#937](https://github.com/justmatias/rulepack/pull/937),
  [`b4c0541`](https://github.com/justmatias/rulepack/commit/b4c0541835e27716aabab425f9c27cdf72c703f4))

- **core**: Migrate core tests to co-located fake adapters
  ([#928](https://github.com/justmatias/rulepack/pull/928),
  [`315a173`](https://github.com/justmatias/rulepack/commit/315a173ef8857b17aae913393b957142180ecb79))

- **core**: Share catalog setup and split multi-purpose tests
  ([#937](https://github.com/justmatias/rulepack/pull/937),
  [`b4c0541`](https://github.com/justmatias/rulepack/commit/b4c0541835e27716aabab425f9c27cdf72c703f4))

- **e2e**: Adopt syrupy cli_snapshot for golden CLI outputs
  ([#927](https://github.com/justmatias/rulepack/pull/927),
  [`4eb8c52`](https://github.com/justmatias/rulepack/commit/4eb8c522673c1d68ba9ae4b93241293639b33800))

- **e2e**: Cover config rules, hook outputs and keep uv.lock rev 3
  ([#927](https://github.com/justmatias/rulepack/pull/927),
  [`4eb8c52`](https://github.com/justmatias/rulepack/commit/4eb8c522673c1d68ba9ae4b93241293639b33800))

- **e2e**: Extend cli_snapshot to doctor, uninstall, config and lint
  ([#927](https://github.com/justmatias/rulepack/pull/927),
  [`4eb8c52`](https://github.com/justmatias/rulepack/commit/4eb8c522673c1d68ba9ae4b93241293639b33800))

- **e2e**: Roll out CliProject and HookProject across remaining suites
  ([#925](https://github.com/justmatias/rulepack/pull/925),
  [`2cd5622`](https://github.com/justmatias/rulepack/commit/2cd562277864f0573c4bfd9512e3b8016ecb0f94))

- **hook**: Share report and runner setup and split two-action tests
  ([#935](https://github.com/justmatias/rulepack/pull/935),
  [`0ddcfc3`](https://github.com/justmatias/rulepack/commit/0ddcfc3370f6087cf463311fa2bcf7e3614ddca2))

- **packs**: Use CliProject and PackSource helpers in e2e tests
  ([#925](https://github.com/justmatias/rulepack/pull/925),
  [`2cd5622`](https://github.com/justmatias/rulepack/commit/2cd562277864f0573c4bfd9512e3b8016ecb0f94))

- **wheel**: Focus installed-wheel smoke tests on packaging
  ([#925](https://github.com/justmatias/rulepack/pull/925),
  [`2cd5622`](https://github.com/justmatias/rulepack/commit/2cd562277864f0573c4bfd9512e3b8016ecb0f94))


## v0.59.2 (2026-12-30)

### Build System

- Add mise test:fast task for local iteration
  ([#920](https://github.com/justmatias/rulepack/pull/920),
  [`e86b552`](https://github.com/justmatias/rulepack/commit/e86b5525b38f1847209787558193fb001d289a9d))

- **deps**: Bump the website group in /website with 2 updates
  ([#924](https://github.com/justmatias/rulepack/pull/924),
  [`ebf5c0a`](https://github.com/justmatias/rulepack/commit/ebf5c0a5c5d63a86d2066267a3de18a82f4ccee0))

- **deps-dev**: Bump hypothesis from 6.177.1 to 6.177.3
  ([#923](https://github.com/justmatias/rulepack/pull/923),
  [`63da3ba`](https://github.com/justmatias/rulepack/commit/63da3bad6df2622fb235a15e96c89b7eceeba62d))

- **deps-dev**: Bump types-pyyaml ([#922](https://github.com/justmatias/rulepack/pull/922),
  [`dd877d5`](https://github.com/justmatias/rulepack/commit/dd877d5f37546615ac7bdba0401df0f82c53cd88))

### Performance Improvements

- Build pack ports only for config --rules ([#921](https://github.com/justmatias/rulepack/pull/921),
  [`e080f69`](https://github.com/justmatias/rulepack/commit/e080f699322d9ac64f75c80056a37e9b33bfe72a))

- Start commands faster by dropping the dishka container
  ([#921](https://github.com/justmatias/rulepack/pull/921),
  [`e080f69`](https://github.com/justmatias/rulepack/commit/e080f699322d9ac64f75c80056a37e9b33bfe72a))

### Refactoring

- Drop docstrings and descriptions that restate code
  ([#907](https://github.com/justmatias/rulepack/pull/907),
  [`64f0fb9`](https://github.com/justmatias/rulepack/commit/64f0fb9841483222a03568046f88079be90ba78d))

- Drop docstrings and field descriptions that restate code
  ([#907](https://github.com/justmatias/rulepack/pull/907),
  [`64f0fb9`](https://github.com/justmatias/rulepack/commit/64f0fb9841483222a03568046f88079be90ba78d))

- Keep only docstrings and descriptions a reader needs
  ([#907](https://github.com/justmatias/rulepack/pull/907),
  [`64f0fb9`](https://github.com/justmatias/rulepack/commit/64f0fb9841483222a03568046f88079be90ba78d))

- Name dependency groups and git adapters for what they are
  ([#921](https://github.com/justmatias/rulepack/pull/921),
  [`e080f69`](https://github.com/justmatias/rulepack/commit/e080f699322d9ac64f75c80056a37e9b33bfe72a))

- Prune redundant docstrings ([#907](https://github.com/justmatias/rulepack/pull/907),
  [`64f0fb9`](https://github.com/justmatias/rulepack/commit/64f0fb9841483222a03568046f88079be90ba78d))

- Prune redundant docstrings and field descriptions
  ([#907](https://github.com/justmatias/rulepack/pull/907),
  [`64f0fb9`](https://github.com/justmatias/rulepack/commit/64f0fb9841483222a03568046f88079be90ba78d))

### Testing

- Copy session git repository templates per test
  ([#910](https://github.com/justmatias/rulepack/pull/910),
  [`e28f1e1`](https://github.com/justmatias/rulepack/commit/e28f1e10e3ae3e1451f2e08713792f2f8180d0b4))

- Drop coverage subprocess patch and cover cli in-process
  ([#917](https://github.com/justmatias/rulepack/pull/917),
  [`7b1c414`](https://github.com/justmatias/rulepack/commit/7b1c414e8e4a30ba372b8976b99308ae3d72f651))

- Write git config directly in test repo init
  ([#909](https://github.com/justmatias/rulepack/pull/909),
  [`be7059d`](https://github.com/justmatias/rulepack/commit/be7059d36b970f9a9236d0ac764de7891ba55355))

- **cli**: Drop misleading comment on help check
  ([#915](https://github.com/justmatias/rulepack/pull/915),
  [`6937e1b`](https://github.com/justmatias/rulepack/commit/6937e1bb8dd2a325db761f7af402b525d2767f80))

- **cli**: Drop redundant plain-text config assertions
  ([#917](https://github.com/justmatias/rulepack/pull/917),
  [`7b1c414`](https://github.com/justmatias/rulepack/commit/7b1c414e8e4a30ba372b8976b99308ae3d72f651))

- **cli**: Exclude the module entrypoint from coverage
  ([#917](https://github.com/justmatias/rulepack/pull/917),
  [`7b1c414`](https://github.com/justmatias/rulepack/commit/7b1c414e8e4a30ba372b8976b99308ae3d72f651))

- **cli**: Run invalid-setting command and hook checks in-process
  ([#915](https://github.com/justmatias/rulepack/pull/915),
  [`6937e1b`](https://github.com/justmatias/rulepack/commit/6937e1bb8dd2a325db761f7af402b525d2767f80))

- **cli**: Test non-UTF-8 stdout escaping in-process
  ([#916](https://github.com/justmatias/rulepack/pull/916),
  [`6831c77`](https://github.com/justmatias/rulepack/commit/6831c7711fadf7eb54b278f7d0b9c739a825efae))

- **lint**: Split the empty changed selection test
  ([#913](https://github.com/justmatias/rulepack/pull/913),
  [`6f2f27c`](https://github.com/justmatias/rulepack/commit/6f2f27ce000daf0fc04b26f849257bfb583e8583))

- **lint**: Use FakeWorkspaceVcs in core selection tests
  ([#913](https://github.com/justmatias/rulepack/pull/913),
  [`6f2f27c`](https://github.com/justmatias/rulepack/commit/6f2f27ce000daf0fc04b26f849257bfb583e8583))

- **packs**: Batch tag creation and pushes in upgrade tests
  ([#919](https://github.com/justmatias/rulepack/pull/919),
  [`327f7a8`](https://github.com/justmatias/rulepack/commit/327f7a85ceab03afcb35d39dd26c7f2a46236808))

- **rules**: Use path_consumer when git locking is not under test
  ([#914](https://github.com/justmatias/rulepack/pull/914),
  [`56e5a31`](https://github.com/justmatias/rulepack/commit/56e5a313aca2217c1db446aebc26f9edd5c76ff5))

- **storage**: Reuse tmp_path across Hypothesis lock round-trip examples
  ([#918](https://github.com/justmatias/rulepack/pull/918),
  [`041647b`](https://github.com/justmatias/rulepack/commit/041647bfe6083ba1203a23228f9e89ed29ea624a))


## v0.59.1 (2026-12-30)

### Bug Fixes

- **hook**: Omit root project prefix on engine errors (#832)
  ([#874](https://github.com/justmatias/rulepack/pull/874),
  [`58689ba`](https://github.com/justmatias/rulepack/commit/58689ba88772dadd089e419a0f0dfe5dca264cfe))


## v0.59.0 (2026-12-30)

### Documentation

- **agents**: Name StrictModel and BoundaryModel in the model rule
  ([#908](https://github.com/justmatias/rulepack/pull/908),
  [`729df8a`](https://github.com/justmatias/rulepack/commit/729df8aaf51c3513ae9772e73783024d6d17e45e))

### Features

- **rules**: Add require-strict-model check
  ([#908](https://github.com/justmatias/rulepack/pull/908),
  [`729df8a`](https://github.com/justmatias/rulepack/commit/729df8aaf51c3513ae9772e73783024d6d17e45e))

- **rules**: Require StrictModel or BoundaryModel for models
  ([#908](https://github.com/justmatias/rulepack/pull/908),
  [`729df8a`](https://github.com/justmatias/rulepack/commit/729df8aaf51c3513ae9772e73783024d6d17e45e))

### Refactoring

- **models**: Name the outside-input base BoundaryModel
  ([#908](https://github.com/justmatias/rulepack/pull/908),
  [`729df8a`](https://github.com/justmatias/rulepack/commit/729df8aaf51c3513ae9772e73783024d6d17e45e))


## v0.58.21 (2026-12-30)

### Bug Fixes

- **config**: Keep packs validate working at a filesystem root
  ([#875](https://github.com/justmatias/rulepack/pull/875),
  [`91d66f5`](https://github.com/justmatias/rulepack/commit/91d66f565f4459202bea28046b95a460dd5bcc70))

- **config**: Validate pack source names and keys
  ([#875](https://github.com/justmatias/rulepack/pull/875),
  [`91d66f5`](https://github.com/justmatias/rulepack/commit/91d66f565f4459202bea28046b95a460dd5bcc70))

- **config**: Validate pack source names and keys (#828)
  ([#875](https://github.com/justmatias/rulepack/pull/875),
  [`91d66f5`](https://github.com/justmatias/rulepack/commit/91d66f565f4459202bea28046b95a460dd5bcc70))

- **lint**: Scan explicit files on other Windows drives
  ([#863](https://github.com/justmatias/rulepack/pull/863),
  [`2bae289`](https://github.com/justmatias/rulepack/commit/2bae289db337edf8d381d996f3d8f8598a7fc757))

### Documentation

- **agents**: Drop adapter-helper rule enforced by a check
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop build-pack rule enforced by a check
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop core I/O rule enforced by a check and contract
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop deep-import rule enforced by a check
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop environment-read rule enforced by a check
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop fake-import ban enforced by a contract
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop port-abstract rule enforced by a check
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop pydantic rule that no check enforces
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Drop rule prose that checks already enforce
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

- **agents**: Keep settings pointer and drop the pydantic-settings ban
  ([#906](https://github.com/justmatias/rulepack/pull/906),
  [`7e6d2f0`](https://github.com/justmatias/rulepack/commit/7e6d2f0e24a0390817e36f1ebe9e1b5e3feb831a))

### Testing

- **config**: Trim redundant source name cases
  ([#875](https://github.com/justmatias/rulepack/pull/875),
  [`91d66f5`](https://github.com/justmatias/rulepack/commit/91d66f565f4459202bea28046b95a460dd5bcc70))


## v0.58.20 (2026-12-30)

### Bug Fixes

- Keep pruning cache files when one is deleted midway
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

### Chores

- **lint**: Catch modules imported by name from a package
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **lint**: Check adapter helpers and port methods
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **lint**: Keep adapter helpers on the adapter class
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **lint**: Reject deep imports into adapters and core
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **lint**: Require abstract methods on ports
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

### Documentation

- Align architecture diagram and cli boundary wording
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Ask to fix lint findings instead of disabling checks
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Say what read_scopes returns ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Update architecture and contributor guides for ports and adapters
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Correct the split models' field descriptions
  ([#872](https://github.com/justmatias/rulepack/pull/872),
  [`8b06ef7`](https://github.com/justmatias/rulepack/commit/8b06ef79b4908986c8f3f08466da7fa25d53721a))

### Refactoring

- Close out the ports and adapters cleanup backlog
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Collect file times inside the pruning function
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Exercise the git source adapter through its port
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Migrate project layout to ports and adapters
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Pass the state directory to the session transaction
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Resolve source paths in the project store
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Share the hook scope reading between install and uninstall
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Stop treating an exceeded deadline as an OSError
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Add core foundation and runtime adapter
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Build adapters with a dishka container
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Cap dishka and name the adapter contract
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Consolidate git behind vcs ports and adapter
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Extract cross-slice domain models into core/models
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Extract engine adapter and core rules
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Extract hook adapters and pure core/hook
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Extract storage adapter and core packs/verify
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Import adapter names from their packages
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Inline the single-caller TOML reader
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Move cli to adapters and enforce hexagonal contracts
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Move lint into pure core ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **arch**: Share vcs adapter fixtures and tidy adapter calls
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Read the matcher from the narrowed hook entry
  ([#873](https://github.com/justmatias/rulepack/pull/873),
  [`f793d67`](https://github.com/justmatias/rulepack/commit/f793d67c67448ee57b3494a57bf6320d53c43c87))

- **hook**: Split hook settings models into unions
  ([#873](https://github.com/justmatias/rulepack/pull/873),
  [`f793d67`](https://github.com/justmatias/rulepack/commit/f793d67c67448ee57b3494a57bf6320d53c43c87))

- **hook**: Split rule, harness and report models into unions
  ([#872](https://github.com/justmatias/rulepack/pull/872),
  [`8b06ef7`](https://github.com/justmatias/rulepack/commit/8b06ef79b4908986c8f3f08466da7fa25d53721a))

- **lint**: Replace check_test_names script with fail hook
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **tests**: Move hook matrices to core and prune CLI duplicates
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **tests**: Move lint and packs matrices below the CLI
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **tests**: Replace FakeProjectStore with the real project store
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **tests**: Split test helpers into pure and integration modules
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

### Testing

- Assert state paths and stop rejections precisely
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Cut parametrized cases that repeat one code path
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Delete tests that only assert their setup or repeat another
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Move lint, packs, config and verify matrices below the CLI
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Prune tests that check setup or repeat a code path
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- Restore the ast-grep launch guarantee and fix the symlink case
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **adapters**: Cover the real-tool guarantees at the adapter seams
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **cli**: Strip COVERAGE_* vars in lazy-import check and fix doc links
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Assert a clean tree before the stop skips pack loading
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Assert full ast-grep timeout message in runner test
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Build the findings reporter with the fake store
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Guard that stop compares uncommitted edits with HEAD
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Guard the history transaction and record at the vcs port
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **hook**: Use the real session store and hook reader
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))

- **lint**: Assert the keys selected through a linked root
  ([#905](https://github.com/justmatias/rulepack/pull/905),
  [`47446de`](https://github.com/justmatias/rulepack/commit/47446deb6429e76f59d919fd34d5846b89d0ce3e))


## v0.58.19 (2026-12-29)

### Bug Fixes

- **config**: Reject empty git sources and a pack named "*"
  ([#871](https://github.com/justmatias/rulepack/pull/871),
  [`3f478e9`](https://github.com/justmatias/rulepack/commit/3f478e975364124580be6f22b045a69b5af51a25))

### Refactoring

- **hook**: Keep the simpler event lookups ([#871](https://github.com/justmatias/rulepack/pull/871),
  [`3f478e9`](https://github.com/justmatias/rulepack/commit/3f478e975364124580be6f22b045a69b5af51a25))

- **lint**: Model scan targeting and outputs as unions
  ([#870](https://github.com/justmatias/rulepack/pull/870),
  [`338d624`](https://github.com/justmatias/rulepack/commit/338d624442bdb1567f45cb7c5f39651fecdc4e5a))

- **lint**: Split StepResult into a discriminated union
  ([#860](https://github.com/justmatias/rulepack/pull/860),
  [`af88590`](https://github.com/justmatias/rulepack/commit/af88590db512f05ea61ec8dd5406e2cd11d26c49))

### Testing

- Cover hook lock contention and run wheel tests on Windows
  ([#869](https://github.com/justmatias/rulepack/pull/869),
  [`7632c8b`](https://github.com/justmatias/rulepack/commit/7632c8b740d473e3b10ec3846c680ca3d60fb941))

- Keep git in tests off the network ([#869](https://github.com/justmatias/rulepack/pull/869),
  [`7632c8b`](https://github.com/justmatias/rulepack/commit/7632c8b740d473e3b10ec3846c680ca3d60fb941))

- **hook**: Cover finding keys and session lock contention
  ([#869](https://github.com/justmatias/rulepack/pull/869),
  [`7632c8b`](https://github.com/justmatias/rulepack/commit/7632c8b740d473e3b10ec3846c680ca3d60fb941))

- **lint**: Share the scan patch type and require full-scan excludes
  ([#870](https://github.com/justmatias/rulepack/pull/870),
  [`338d624`](https://github.com/justmatias/rulepack/commit/338d624442bdb1567f45cb7c5f39651fecdc4e5a))

- **wheel**: Cover more commands and run wheel tests on Windows
  ([#869](https://github.com/justmatias/rulepack/pull/869),
  [`7632c8b`](https://github.com/justmatias/rulepack/commit/7632c8b740d473e3b10ec3846c680ca3d60fb941))


## v0.58.18 (2026-12-29)

### Bug Fixes

- **hook**: Ignore non-table top-level keys in Antigravity hook files
  ([#862](https://github.com/justmatias/rulepack/pull/862),
  [`f41922a`](https://github.com/justmatias/rulepack/commit/f41922a6a8226c44cfe20d7295d2d64914a9ddcb))


## v0.58.17 (2026-12-29)

### Bug Fixes

- **engine**: Time out ast-grep runs outside agent hooks
  ([#861](https://github.com/justmatias/rulepack/pull/861),
  [`5439f26`](https://github.com/justmatias/rulepack/commit/5439f26adf21b2cd495c1328a54187fb287a6265))


## v0.58.16 (2026-12-29)

### Bug Fixes

- Ignore relative XDG_CACHE_HOME paths ([#855](https://github.com/justmatias/rulepack/pull/855),
  [`a204897`](https://github.com/justmatias/rulepack/commit/a2048975b3445df41913b3fd717714338b44ebe0))

- **init**: Skip dangling symlinks instead of writing through them
  ([#859](https://github.com/justmatias/rulepack/pull/859),
  [`3d7dc43`](https://github.com/justmatias/rulepack/commit/3d7dc435336201499ea9dc274aeed9f55dd4b400))

### Testing

- Cover empty and unset XDG_CACHE_HOME ([#855](https://github.com/justmatias/rulepack/pull/855),
  [`a204897`](https://github.com/justmatias/rulepack/commit/a2048975b3445df41913b3fd717714338b44ebe0))


## v0.58.15 (2026-12-29)

### Bug Fixes

- **hook**: Check the rulepack program in chained hook commands
  ([#858](https://github.com/justmatias/rulepack/pull/858),
  [`e501679`](https://github.com/justmatias/rulepack/commit/e501679d90bf0286e3378477e917c08c570b1f4d))

### Documentation

- **hook**: Align severity docs and follow up finding validation
  ([#857](https://github.com/justmatias/rulepack/pull/857),
  [`0c9a7c1`](https://github.com/justmatias/rulepack/commit/0c9a7c1befb6e0dd535941beef6f88a9c2f4df17))

### Refactoring

- **engine**: Tighten Finding validation at the stream boundary
  ([#856](https://github.com/justmatias/rulepack/pull/856),
  [`3ba6ead`](https://github.com/justmatias/rulepack/commit/3ba6eadfe99f4980266f9cfb4b2904cadabb0f7c))

- **hook**: Decode harness payloads straight into HookInput
  ([#854](https://github.com/justmatias/rulepack/pull/854),
  [`23a9096`](https://github.com/justmatias/rulepack/commit/23a9096cd134f96a276e8ece738183fc3f9fcd52))

### Testing

- **hook**: Commit the violation so only fail-open can keep it
  ([#854](https://github.com/justmatias/rulepack/pull/854),
  [`23a9096`](https://github.com/justmatias/rulepack/commit/23a9096cd134f96a276e8ece738183fc3f9fcd52))


## v0.58.14 (2026-12-29)

### Bug Fixes

- **packs**: Redact credentials from git source URLs
  ([#852](https://github.com/justmatias/rulepack/pull/852),
  [`1365256`](https://github.com/justmatias/rulepack/commit/13652568d53b20b686e8f9110f8b664c835170d8))


## v0.58.13 (2026-12-29)

### Bug Fixes

- **deps**: Require pydantic>=2.11 for sgconfig validation
  ([#853](https://github.com/justmatias/rulepack/pull/853),
  [`f284f9f`](https://github.com/justmatias/rulepack/commit/f284f9f0650b64c0795b5f0eda6e542867dd2d52))

- **lint**: Catch YAML submodule imports in the YAML loader check
  ([#851](https://github.com/justmatias/rulepack/pull/851),
  [`9f381a1`](https://github.com/justmatias/rulepack/commit/9f381a1f6e349c8ee380883f80ed8ab3f3c1c80c))

### Chores

- Drop redundant pydantic version comment ([#853](https://github.com/justmatias/rulepack/pull/853),
  [`f284f9f`](https://github.com/justmatias/rulepack/commit/f284f9f0650b64c0795b5f0eda6e542867dd2d52))

### Refactoring

- Remove small wrappers, duplicate models, and unused exports
  ([#847](https://github.com/justmatias/rulepack/pull/847),
  [`36e22e1`](https://github.com/justmatias/rulepack/commit/36e22e1716fa518bad41b5c10c5b7fa30d5d6b55))


## v0.58.12 (2026-12-29)

### Bug Fixes

- Accept a UTF-8 BOM in TOML and hook settings
  ([#844](https://github.com/justmatias/rulepack/pull/844),
  [`04c9594`](https://github.com/justmatias/rulepack/commit/04c959436867d0284b2838fb8e6ee4e78feffecb))

### Refactoring

- **hook**: Unify hook file reading and settings planning
  ([#846](https://github.com/justmatias/rulepack/pull/846),
  [`d476365`](https://github.com/justmatias/rulepack/commit/d476365edf267c0ec6793f306a3df92cf15cdd45))

- **hooks**: Fold session reporting into hook state
  ([#845](https://github.com/justmatias/rulepack/pull/845),
  [`18830e4`](https://github.com/justmatias/rulepack/commit/18830e4c89f796c9ec1adf346ded9ea14ab7d913))

### Testing

- Assert the old ref and cover doctor with a BOM file
  ([#844](https://github.com/justmatias/rulepack/pull/844),
  [`04c9594`](https://github.com/justmatias/rulepack/commit/04c959436867d0284b2838fb8e6ee4e78feffecb))

- **packs**: Read and write the BOM fixture as UTF-8 on Windows
  ([#844](https://github.com/justmatias/rulepack/pull/844),
  [`04c9594`](https://github.com/justmatias/rulepack/commit/04c959436867d0284b2838fb8e6ee4e78feffecb))


## v0.58.11 (2026-12-29)

### Bug Fixes

- **packs**: Report config-only ref upgrades
  ([#811](https://github.com/justmatias/rulepack/pull/811),
  [`f2c7c5f`](https://github.com/justmatias/rulepack/commit/f2c7c5f566c0edf6324db3d8d3ce038aa6575fb0))

### Refactoring

- Move rule-test exits to engine and collapse verify and scan
  ([#843](https://github.com/justmatias/rulepack/pull/843),
  [`fcb542c`](https://github.com/justmatias/rulepack/commit/fcb542cf3186fdab7fc3838c8319a8f679d2f36e))

### Testing

- **packs**: Simplify drifted-config upgrade tests
  ([#811](https://github.com/justmatias/rulepack/pull/811),
  [`f2c7c5f`](https://github.com/justmatias/rulepack/commit/f2c7c5f566c0edf6324db3d8d3ce038aa6575fb0))


## v0.58.10 (2026-12-29)

### Bug Fixes

- **packs**: Keep the locked commit when the lock has the newest tag
  ([#841](https://github.com/justmatias/rulepack/pull/841),
  [`2141bcc`](https://github.com/justmatias/rulepack/commit/2141bcce01c22fe7c8e1d02515174bf3351c7c40))

### Refactoring

- **packs**: Consolidate planning and upgrade into locking
  ([#841](https://github.com/justmatias/rulepack/pull/841),
  [`2141bcc`](https://github.com/justmatias/rulepack/commit/2141bcce01c22fe7c8e1d02515174bf3351c7c40))

- **packs**: Group source locking in SourceLocker
  ([#841](https://github.com/justmatias/rulepack/pull/841),
  [`2141bcc`](https://github.com/justmatias/rulepack/commit/2141bcce01c22fe7c8e1d02515174bf3351c7c40))

- **rules**: Collapse sgconfig planning DTOs
  ([#842](https://github.com/justmatias/rulepack/pull/842),
  [`ea4b201`](https://github.com/justmatias/rulepack/commit/ea4b20112b8bcdf5c8bfbcd6b703250ed6610d80))


## v0.58.9 (2026-12-28)

### Bug Fixes

- Accept bounded hook reports in the latency profiler
  ([#838](https://github.com/justmatias/rulepack/pull/838),
  [`2c70e6b`](https://github.com/justmatias/rulepack/commit/2c70e6b4710f8afaa5c0156a505a3f3c21f22b44))

### Refactoring

- **packs**: Build PackCheck entries in SourceCatalog
  ([#839](https://github.com/justmatias/rulepack/pull/839),
  [`1dbb478`](https://github.com/justmatias/rulepack/commit/1dbb478a24f10917f2821ba8a45b6a927fdc1e7b))

- **packs**: Drop the unused commit on path sources
  ([#839](https://github.com/justmatias/rulepack/pull/839),
  [`1dbb478`](https://github.com/justmatias/rulepack/commit/1dbb478a24f10917f2821ba8a45b6a927fdc1e7b))

- **utils**: Capture git output through temporary files
  ([#840](https://github.com/justmatias/rulepack/pull/840),
  [`053ae19`](https://github.com/justmatias/rulepack/commit/053ae19f79539ea64c19c11a3299156be1ad43aa))

### Testing

- Remove the latency profiler regression test
  ([#838](https://github.com/justmatias/rulepack/pull/838),
  [`2c70e6b`](https://github.com/justmatias/rulepack/commit/2c70e6b4710f8afaa5c0156a505a3f3c21f22b44))


## v0.58.8 (2026-12-28)

### Bug Fixes

- **packs**: Read pack YAML values the way ast-grep does
  ([#802](https://github.com/justmatias/rulepack/pull/802),
  [`06cf86b`](https://github.com/justmatias/rulepack/commit/06cf86b922655abc01ce5657d3934e9daa54cdd8))

### Refactoring

- **sgconfig**: Split sgconfig into a package
  ([#809](https://github.com/justmatias/rulepack/pull/809),
  [`a097d3b`](https://github.com/justmatias/rulepack/commit/a097d3b2ad57a4b5de7f80595735f4a60d944a3a))

### Testing

- **lint**: Cover number-like regex strings in pack and personal rules
  ([#802](https://github.com/justmatias/rulepack/pull/802),
  [`06cf86b`](https://github.com/justmatias/rulepack/commit/06cf86b922655abc01ce5657d3934e9daa54cdd8))

- **sgconfig**: Inline single-use scalar fixtures
  ([#802](https://github.com/justmatias/rulepack/pull/802),
  [`06cf86b`](https://github.com/justmatias/rulepack/commit/06cf86b922655abc01ce5657d3934e9daa54cdd8))


## v0.58.7 (2026-12-28)

### Bug Fixes

- Escape U+007F when writing TOML strings ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Keep packs.toml inside its source ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Reject bad pack input and settings without crashing
  ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Report a commit that cannot be extracted ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Report a packs.toml that links to itself ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Report invalid environment settings without a traceback
  ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

### Refactoring

- Access settings as attributes again ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Catch settings errors in the CLI ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Read settings through a cached function ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Render rulepack.lock with tomlkit ([#804](https://github.com/justmatias/rulepack/pull/804),
  [`266e784`](https://github.com/justmatias/rulepack/commit/266e784a4a448ac3da8006232d8f3f4c5518af47))

### Testing

- Reuse the lock and hook event fixtures ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))

- Share the invalid git timeout fixture ([#800](https://github.com/justmatias/rulepack/pull/800),
  [`c92a625`](https://github.com/justmatias/rulepack/commit/c92a625238162416faa612a65b99ab38dc09ba64))


## v0.58.6 (2026-12-28)

### Bug Fixes

- List applicable files per batch of a long file selection
  ([#794](https://github.com/justmatias/rulepack/pull/794),
  [`cf3ce7e`](https://github.com/justmatias/rulepack/commit/cf3ce7ee1e0f219a1638de004e314f4d52f05027))

- Reject an ast-grep trace without a rule summary
  ([#794](https://github.com/justmatias/rulepack/pull/794),
  [`cf3ce7e`](https://github.com/justmatias/rulepack/commit/cf3ce7ee1e0f219a1638de004e314f4d52f05027))

- Stop hook uninstall and ast-grep parsing from misreading input
  ([#794](https://github.com/justmatias/rulepack/pull/794),
  [`cf3ce7e`](https://github.com/justmatias/rulepack/commit/cf3ce7ee1e0f219a1638de004e314f4d52f05027))

- **hook**: Keep a hook that runs a second command on uninstall
  ([#794](https://github.com/justmatias/rulepack/pull/794),
  [`cf3ce7e`](https://github.com/justmatias/rulepack/commit/cf3ce7ee1e0f219a1638de004e314f4d52f05027))

- **hook**: Match a symlinked Antigravity workspace to the edit
  ([#794](https://github.com/justmatias/rulepack/pull/794),
  [`cf3ce7e`](https://github.com/justmatias/rulepack/commit/cf3ce7ee1e0f219a1638de004e314f4d52f05027))

### Testing

- Trim redundant subprocess runs in scan and uninstall tests
  ([#794](https://github.com/justmatias/rulepack/pull/794),
  [`cf3ce7e`](https://github.com/justmatias/rulepack/commit/cf3ce7ee1e0f219a1638de004e314f4d52f05027))


## v0.58.5 (2026-12-28)

### Bug Fixes

- **packs**: Report the configured git timeout on every platform
  ([#808](https://github.com/justmatias/rulepack/pull/808),
  [`84defe8`](https://github.com/justmatias/rulepack/commit/84defe85a648b77fea8ba345ea71be6001e374c4))

### Build System

- Allowlist package imports in import-linter
  ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- Close blind spots in the local lint rules
  ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- Fail pylint on useless suppressions ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- Fail static checks on typing and import-boundary gaps
  ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- Report useless pylint suppressions ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- Tighten mypy and pydantic-mypy checks ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- **deps**: Bump wcmatch from 13.0.1 to 13.0.2
  ([#798](https://github.com/justmatias/rulepack/pull/798),
  [`3d81a86`](https://github.com/justmatias/rulepack/commit/3d81a86ef4f532852b8ddf74f1480b6b76c3c7f3))

- **deps-dev**: Bump hypothesis from 6.177.0 to 6.177.1
  ([#797](https://github.com/justmatias/rulepack/pull/797),
  [`db74f56`](https://github.com/justmatias/rulepack/commit/db74f56f0fccbd6649c97dc2a0b5309b58b98ea9))

- **deps-dev**: Bump import-linter from 2.17 to 2.18
  ([#799](https://github.com/justmatias/rulepack/pull/799),
  [`d1fdfbf`](https://github.com/justmatias/rulepack/commit/d1fdfbf3db84786d5380ef574045b1f547311635))

- **deps-dev**: Bump types-pyyaml ([#795](https://github.com/justmatias/rulepack/pull/795),
  [`d8cf273`](https://github.com/justmatias/rulepack/commit/d8cf273d0aa14ad9e8695d9c7e419cf7ec81bf2e))

### Chores

- **deps**: Bump https://github.com/gitleaks/gitleaks
  ([#796](https://github.com/justmatias/rulepack/pull/796),
  [`83e9eb8`](https://github.com/justmatias/rulepack/commit/83e9eb80553c235fb483efb4c67acc9b74bd4728))

- **lint**: Use the pack's no-real-clock-in-tests check
  ([#772](https://github.com/justmatias/rulepack/pull/772),
  [`815c656`](https://github.com/justmatias/rulepack/commit/815c6566d431c959b0199ed088f79c1680587911))

- **skills**: Keep three skills in both agent locations
  ([#773](https://github.com/justmatias/rulepack/pull/773),
  [`72dbf49`](https://github.com/justmatias/rulepack/commit/72dbf49a0eb390bfe184eb37f10ac701768df52d))

### Continuous Integration

- Align local lint with CI and drop an unused permission
  ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- Let semantic-release move the major version tag
  ([#806](https://github.com/justmatias/rulepack/pull/806),
  [`c626fa1`](https://github.com/justmatias/rulepack/commit/c626fa13764981a13e34dcece6020d6f5dedc00c))

- Name the lint step after the task it runs
  ([#807](https://github.com/justmatias/rulepack/pull/807),
  [`3cee9bf`](https://github.com/justmatias/rulepack/commit/3cee9bf6929211801d0536844d9def77b97aae04))

- Remove the duplicate twine check from the publish job
  ([#801](https://github.com/justmatias/rulepack/pull/801),
  [`b397ad4`](https://github.com/justmatias/rulepack/commit/b397ad49bf77e70b12769741b7db85608df3c0ca))

- Replace pip-audit with uv audit ([#791](https://github.com/justmatias/rulepack/pull/791),
  [`689fa17`](https://github.com/justmatias/rulepack/commit/689fa176e12df3ed6e2dfb3cfb783e0f6492fc09))

- Use Dependabot for pre-commit hooks and uv run for mypy/pylint
  ([#792](https://github.com/justmatias/rulepack/pull/792),
  [`8482d57`](https://github.com/justmatias/rulepack/commit/8482d57dfda7b54225effc44b0d83184d39e0ce7))

- **deps**: Update pre-commit hooks with Dependabot
  ([#792](https://github.com/justmatias/rulepack/pull/792),
  [`8482d57`](https://github.com/justmatias/rulepack/commit/8482d57dfda7b54225effc44b0d83184d39e0ce7))

- **lint**: Run mypy and pylint through uv run
  ([#792](https://github.com/justmatias/rulepack/pull/792),
  [`8482d57`](https://github.com/justmatias/rulepack/commit/8482d57dfda7b54225effc44b0d83184d39e0ce7))

### Refactoring

- Build models through their own factory methods
  ([#774](https://github.com/justmatias/rulepack/pull/774),
  [`d9c0c4e`](https://github.com/justmatias/rulepack/commit/d9c0c4e2cb8a89b958e56267f07ad0725e33655d))

- Keep git and path sources as distinct types
  ([#808](https://github.com/justmatias/rulepack/pull/808),
  [`84defe8`](https://github.com/justmatias/rulepack/commit/84defe85a648b77fea8ba345ea71be6001e374c4))

- **packs**: Let each source variant answer for itself
  ([#808](https://github.com/justmatias/rulepack/pull/808),
  [`84defe8`](https://github.com/justmatias/rulepack/commit/84defe85a648b77fea8ba345ea71be6001e374c4))

### Testing

- Cut repeated setup and make generated values repeatable
  ([#790](https://github.com/justmatias/rulepack/pull/790),
  [`f597a79`](https://github.com/justmatias/rulepack/commit/f597a7904cf7eff05ca9ceae35fab24412accf12))

- Inline two single-use selection fixtures ([#770](https://github.com/justmatias/rulepack/pull/770),
  [`55119ae`](https://github.com/justmatias/rulepack/commit/55119ae5851c836fa3cd8bd0fb45748c07f82c3e))

- Name the callable types that CLI fixtures share
  ([#790](https://github.com/justmatias/rulepack/pull/790),
  [`f597a79`](https://github.com/justmatias/rulepack/commit/f597a7904cf7eff05ca9ceae35fab24412accf12))

- Put single-use cases beside their tests ([#790](https://github.com/justmatias/rulepack/pull/790),
  [`f597a79`](https://github.com/justmatias/rulepack/commit/f597a7904cf7eff05ca9ceae35fab24412accf12))

- Seed the model factories before each test
  ([#790](https://github.com/justmatias/rulepack/pull/790),
  [`f597a79`](https://github.com/justmatias/rulepack/commit/f597a7904cf7eff05ca9ceae35fab24412accf12))

- Turn on pytest strict mode ([#790](https://github.com/justmatias/rulepack/pull/790),
  [`f597a79`](https://github.com/justmatias/rulepack/commit/f597a7904cf7eff05ca9ceae35fab24412accf12))


## v0.58.4 (2026-12-27)

### Bug Fixes

- **packs**: Show the ref move for unlocked sources
  ([#768](https://github.com/justmatias/rulepack/pull/768),
  [`92d4e75`](https://github.com/justmatias/rulepack/commit/92d4e75ea6b14b3735222b7a211907ddde713212))

### Refactoring

- **packs**: Choose an upgrade's old ref in one place
  ([#768](https://github.com/justmatias/rulepack/pull/768),
  [`92d4e75`](https://github.com/justmatias/rulepack/commit/92d4e75ea6b14b3735222b7a211907ddde713212))

### Testing

- **packs**: Share the setup that points a source at a ref
  ([#768](https://github.com/justmatias/rulepack/pull/768),
  [`92d4e75`](https://github.com/justmatias/rulepack/commit/92d4e75ea6b14b3735222b7a211907ddde713212))


## v0.58.3 (2026-12-27)

### Chores

- **config**: Autoupdate pre-commit hooks ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **config**: Autoupdate pre-commit hooks ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **packs**: Upgrade mstack to v11.0.0 ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **packs**: Upgrade rule sources ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **packs**: Upgrade rule sources ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

### Performance Improvements

- Speed up lint and agent hooks ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **hook**: Print each rule message once per report
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **hook**: Probe git once and skip clean trees in hook stop
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **hook**: Skip pack loading when hook stop has nothing to scan
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **packs**: Cache the checks read from a locked commit
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **rules**: Write selected pack checks into one rule file
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

### Refactoring

- **lint**: Keep the git diff probe for uncommitted files
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **packs**: Drop digest header from catalog cache entries
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **packs**: Drop redundant comments and docstrings
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

### Testing

- Keep three merged tests in their readable form
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- Merge repeated cases and drop redundant tests
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- Name the contract in two merged tests ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- Remove tests that other tests already cover
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **cli**: Parametrize the init, personal-rules and short-help pairs
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **config**: Merge the unknown key cases ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **config**: Parametrize the unknown-key cases
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **engine**: Parametrize the inspection outcomes
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **engine**: Reuse the batched scan fixture
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **hook**: Assert one explained line across two projects
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **hook**: Drop a stop assertion that cannot fail
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **hook**: Parametrize the scan-filter and post-edit attribution cases
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **packs**: Merge upgrade no-op and valid source cases
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **packs**: Parametrize the locked-ref and valid-layout cases
  ([#765](https://github.com/justmatias/rulepack/pull/765),
  [`7b4019e`](https://github.com/justmatias/rulepack/commit/7b4019ea76b8440480a4e6699009ed89b32516ca))

- **packs**: Share the catalog directory fixture
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))

- **rules**: Name the two-check fixture for what it writes
  ([#764](https://github.com/justmatias/rulepack/pull/764),
  [`a62c372`](https://github.com/justmatias/rulepack/commit/a62c3729915a19e503ae44c6bef1c58d72c90306))


## v0.58.2 (2026-12-26)

### Bug Fixes

- **hook**: Warn instead of crashing on a damaged session lock
  ([#752](https://github.com/justmatias/rulepack/pull/752),
  [`4d669d2`](https://github.com/justmatias/rulepack/commit/4d669d2c627f4bc1467cf37c064cb83983924027))


## v0.58.1 (2026-12-26)

### Bug Fixes

- **hook**: Report a broken rule when a local rule shares its ID
  ([#751](https://github.com/justmatias/rulepack/pull/751),
  [`e4c5bfb`](https://github.com/justmatias/rulepack/commit/e4c5bfbb05bd6d00e9737bff5c22a4dbd7abe292))

### Testing

- **cli**: Reuse the broken rule writer in shared-ID tests
  ([#751](https://github.com/justmatias/rulepack/pull/751),
  [`e4c5bfb`](https://github.com/justmatias/rulepack/commit/e4c5bfbb05bd6d00e9737bff5c22a4dbd7abe292))


## v0.58.0 (2026-12-26)

### Features

- **hook**: Remove agent hooks with rulepack hook uninstall
  ([#747](https://github.com/justmatias/rulepack/pull/747),
  [`d987557`](https://github.com/justmatias/rulepack/commit/d987557ee19f03c19f35e743ed5e6b56c96927e2))

### Refactoring

- **hook**: Move format_hook_location to discovery
  ([#747](https://github.com/justmatias/rulepack/pull/747),
  [`d987557`](https://github.com/justmatias/rulepack/commit/d987557ee19f03c19f35e743ed5e6b56c96927e2))

### Testing

- **hook**: Assert both scopes' files after an uninstall
  ([#747](https://github.com/justmatias/rulepack/pull/747),
  [`d987557`](https://github.com/justmatias/rulepack/commit/d987557ee19f03c19f35e743ed5e6b56c96927e2))


## v0.57.1 (2026-12-26)

### Bug Fixes

- **deps**: Require ast-grep 0.51.4 or newer
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

- **lint**: Ignore exclusions that keep a doubled slash
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

- **lint**: Keep an escaped trailing space in exclusions
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

- **lint**: Match full-scan exclusions in targeted scans
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

- **lint**: Strip trailing spaces after even backslash runs
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

### Chores

- **packs**: Upgrade rule sources ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

### Refactoring

- **lint**: Make the exclusion matching steps readable
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

- **lint**: Separate exclusion parsing from matching
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

### Testing

- **hook**: Compare hook output with lint --changed-lines
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))

- **lint**: Tighten scan consistency tests and reuse helpers
  ([#745](https://github.com/justmatias/rulepack/pull/745),
  [`49696fa`](https://github.com/justmatias/rulepack/commit/49696fa4784469c5fd3e085e52eb27e2ace722f2))


## v0.57.0 (2026-12-24)

### Bug Fixes

- **hook**: Read a blank settings file as empty in hook doctor
  ([#744](https://github.com/justmatias/rulepack/pull/744),
  [`51534b3`](https://github.com/justmatias/rulepack/commit/51534b35b0006c16e72b0c1768d2ed4ec52b4b14))

### Chores

- **packs**: Upgrade rule sources ([#744](https://github.com/justmatias/rulepack/pull/744),
  [`51534b3`](https://github.com/justmatias/rulepack/commit/51534b35b0006c16e72b0c1768d2ed4ec52b4b14))

### Features

- **hook**: Install agent hooks with rulepack hook install
  ([#744](https://github.com/justmatias/rulepack/pull/744),
  [`51534b3`](https://github.com/justmatias/rulepack/commit/51534b35b0006c16e72b0c1768d2ed4ec52b4b14))

### Refactoring

- **hook**: Flatten the install command's branches
  ([#744](https://github.com/justmatias/rulepack/pull/744),
  [`51534b3`](https://github.com/justmatias/rulepack/commit/51534b35b0006c16e72b0c1768d2ed4ec52b4b14))


## v0.56.0 (2026-12-24)

### Chores

- **packs**: Upgrade rule sources ([#742](https://github.com/justmatias/rulepack/pull/742),
  [`6709fbe`](https://github.com/justmatias/rulepack/commit/6709fbec9ad60ad3d27500ee190852a34ccc03fe))

- **packs**: Upgrade rule sources ([#741](https://github.com/justmatias/rulepack/pull/741),
  [`a281f43`](https://github.com/justmatias/rulepack/commit/a281f433f129bfb6b69aac429cb918fb1cb4959b))

### Documentation

- **scan**: Document inline ast-grep-ignore exceptions
  ([#741](https://github.com/justmatias/rulepack/pull/741),
  [`a281f43`](https://github.com/justmatias/rulepack/commit/a281f433f129bfb6b69aac429cb918fb1cb4959b))

### Features

- **lint**: Let --changed report only findings on changed lines
  ([#742](https://github.com/justmatias/rulepack/pull/742),
  [`6709fbe`](https://github.com/justmatias/rulepack/commit/6709fbec9ad60ad3d27500ee190852a34ccc03fe))

### Refactoring

- **lint**: Move changed-line reading out of the hook
  ([#742](https://github.com/justmatias/rulepack/pull/742),
  [`6709fbe`](https://github.com/justmatias/rulepack/commit/6709fbec9ad60ad3d27500ee190852a34ccc03fe))


## v0.55.2 (2026-12-24)

### Bug Fixes

- **engine**: Fail lint when a signal kills an ast-grep batch
  ([#740](https://github.com/justmatias/rulepack/pull/740),
  [`9fc9a7f`](https://github.com/justmatias/rulepack/commit/9fc9a7f0047594ba2766c953b92bf938a2532fe0))

### Chores

- **packs**: Upgrade rule sources ([#740](https://github.com/justmatias/rulepack/pull/740),
  [`9fc9a7f`](https://github.com/justmatias/rulepack/commit/9fc9a7f0047594ba2766c953b92bf938a2532fe0))


## v0.55.1 (2026-12-24)

### Bug Fixes

- **engine**: Report the exit code when ast-grep fails silently
  ([#509](https://github.com/justmatias/rulepack/pull/509),
  [`d4ef0e1`](https://github.com/justmatias/rulepack/commit/d4ef0e121c2d6762cbfe0612aeefc56b36ef6217))

- **engine**: Run bundled ast-grep on Windows and name silent failures
  ([#509](https://github.com/justmatias/rulepack/pull/509),
  [`d4ef0e1`](https://github.com/justmatias/rulepack/commit/d4ef0e121c2d6762cbfe0612aeefc56b36ef6217))

- **engine**: Start bundled ast-grep without a Windows PATH change
  ([#509](https://github.com/justmatias/rulepack/pull/509),
  [`d4ef0e1`](https://github.com/justmatias/rulepack/commit/d4ef0e121c2d6762cbfe0612aeefc56b36ef6217))

### Chores

- **lint**: Block direct os.environ reads outside utils/environment.py
  ([#509](https://github.com/justmatias/rulepack/pull/509),
  [`d4ef0e1`](https://github.com/justmatias/rulepack/commit/d4ef0e121c2d6762cbfe0612aeefc56b36ef6217))

- **packs**: Upgrade rule sources ([#509](https://github.com/justmatias/rulepack/pull/509),
  [`d4ef0e1`](https://github.com/justmatias/rulepack/commit/d4ef0e121c2d6762cbfe0612aeefc56b36ef6217))

### Refactoring

- **utils**: Keep environment access in one module
  ([#509](https://github.com/justmatias/rulepack/pull/509),
  [`d4ef0e1`](https://github.com/justmatias/rulepack/commit/d4ef0e121c2d6762cbfe0612aeefc56b36ef6217))

### Testing

- **engine**: Share the child process that prints PATH
  ([#509](https://github.com/justmatias/rulepack/pull/509),
  [`d4ef0e1`](https://github.com/justmatias/rulepack/commit/d4ef0e121c2d6762cbfe0612aeefc56b36ef6217))


## v0.55.0 (2026-12-24)

### Bug Fixes

- **hook**: Avoid false duplicate and missing hook checks
  ([#733](https://github.com/justmatias/rulepack/pull/733),
  [`07eafc3`](https://github.com/justmatias/rulepack/commit/07eafc3fd00e5c76640fbe05d8dbcc9398c50b54))

- **hook**: Count duplicate hooks that read the same in doctor
  ([#733](https://github.com/justmatias/rulepack/pull/733),
  [`07eafc3`](https://github.com/justmatias/rulepack/commit/07eafc3fd00e5c76640fbe05d8dbcc9398c50b54))

- **hook**: Tell apart duplicate hooks listed by doctor
  ([#733](https://github.com/justmatias/rulepack/pull/733),
  [`07eafc3`](https://github.com/justmatias/rulepack/commit/07eafc3fd00e5c76640fbe05d8dbcc9398c50b54))

### Chores

- **packs**: Upgrade rule sources ([#733](https://github.com/justmatias/rulepack/pull/733),
  [`07eafc3`](https://github.com/justmatias/rulepack/commit/07eafc3fd00e5c76640fbe05d8dbcc9398c50b54))

- **packs**: Upgrade rule sources ([#731](https://github.com/justmatias/rulepack/pull/731),
  [`7ada29c`](https://github.com/justmatias/rulepack/commit/7ada29cd92b1ccf05274145f6529b61e140e1483))

- **website**: Patch domutils for six Dependabot alerts
  ([#734](https://github.com/justmatias/rulepack/pull/734),
  [`d9b4bd9`](https://github.com/justmatias/rulepack/commit/d9b4bd98f9af183faedd1d7ae439ed804eb27fe9))

### Features

- **hook**: Flag duplicate and missing hooks in hook doctor
  ([#733](https://github.com/justmatias/rulepack/pull/733),
  [`07eafc3`](https://github.com/justmatias/rulepack/commit/07eafc3fd00e5c76640fbe05d8dbcc9398c50b54))

### Refactoring

- **sgconfig**: Open both checks layouts in one place
  ([#731](https://github.com/justmatias/rulepack/pull/731),
  [`7ada29c`](https://github.com/justmatias/rulepack/commit/7ada29cd92b1ccf05274145f6529b61e140e1483))

### Testing

- Run most hook and init CLI tests in-process
  ([#732](https://github.com/justmatias/rulepack/pull/732),
  [`812178e`](https://github.com/justmatias/rulepack/commit/812178e6586a5bb6bb5b7f226c70ecc9208343f6))

- Run most hook CLI tests in-process, cutting suite time 30%
  ([#732](https://github.com/justmatias/rulepack/pull/732),
  [`812178e`](https://github.com/justmatias/rulepack/commit/812178e6586a5bb6bb5b7f226c70ecc9208343f6))

- Tighten the hook timeout check and drop an unneeded process
  ([#732](https://github.com/justmatias/rulepack/pull/732),
  [`812178e`](https://github.com/justmatias/rulepack/commit/812178e6586a5bb6bb5b7f226c70ecc9208343f6))


## v0.54.5 (2026-12-24)

### Bug Fixes

- **hook**: Hide old findings when a scan covers many files
  ([#728](https://github.com/justmatias/rulepack/pull/728),
  [`b4fa79b`](https://github.com/justmatias/rulepack/commit/b4fa79b4d3af94566a9a09576f4ff867d62afa2b))


## v0.54.4 (2026-12-23)

### Bug Fixes

- **cli**: Describe the right JSON in packs list --help
  ([#700](https://github.com/justmatias/rulepack/pull/700),
  [`dcc62e6`](https://github.com/justmatias/rulepack/commit/dcc62e693eb00ac3221aafd1d9d2c0780d7d0f26))

- **cli**: Stop config --rules logging a lint message
  ([#695](https://github.com/justmatias/rulepack/pull/695),
  [`97b2e69`](https://github.com/justmatias/rulepack/commit/97b2e6928e29b507689bad968098f1715834482b))

- **cli**: Stop crashing on characters the console cannot encode
  ([#696](https://github.com/justmatias/rulepack/pull/696),
  [`a4bd1bf`](https://github.com/justmatias/rulepack/commit/a4bd1bfa5e89aa57cd0946312cead2afd215a746))

- **config**: Report invalid TOML and YAML files in one short format
  ([#701](https://github.com/justmatias/rulepack/pull/701),
  [`668fcde`](https://github.com/justmatias/rulepack/commit/668fcded0553f618ae9cc9ae2567a28eb2699a04))

- **lint**: Say no files to scan when the selection is empty
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- **packs**: Keep source git commands off the hook's repository
  ([#722](https://github.com/justmatias/rulepack/pull/722),
  [`0e59037`](https://github.com/justmatias/rulepack/commit/0e5903730843480ac125fcf62fe40d8d9bf1ffd8))

- **packs**: Name the source when a git command exits with an error
  ([#715](https://github.com/justmatias/rulepack/pull/715),
  [`398792f`](https://github.com/justmatias/rulepack/commit/398792f39ee72fde558cd8b2dd3c565daf5b0f0f))

- **packs**: Stop source fetches from changing the hook's repository
  ([#722](https://github.com/justmatias/rulepack/pull/722),
  [`0e59037`](https://github.com/justmatias/rulepack/commit/0e5903730843480ac125fcf62fe40d8d9bf1ffd8))

### Chores

- **config**: Autoupdate pre-commit hooks
  ([`6b40fc6`](https://github.com/justmatias/rulepack/commit/6b40fc6e5d1a6fa5789b33933adae9340b8ec370))

- **config**: Autoupdate pre-commit hooks ([#687](https://github.com/justmatias/rulepack/pull/687),
  [`0eee43a`](https://github.com/justmatias/rulepack/commit/0eee43ad9ee4c227392eeedad149c3b9104f6cc7))

- **config**: Autoupdate pre-commit hooks ([#686](https://github.com/justmatias/rulepack/pull/686),
  [`c79a624`](https://github.com/justmatias/rulepack/commit/c79a6243fb37fef50afd2e6c893ffa074f532139))

- **config**: Autoupdate pre-commit hooks ([#685](https://github.com/justmatias/rulepack/pull/685),
  [`f23f224`](https://github.com/justmatias/rulepack/commit/f23f224fa438b3d2a1a2a96b83568741b834cb3e))

- **config**: Autoupdate pre-commit hooks ([#692](https://github.com/justmatias/rulepack/pull/692),
  [`0b78362`](https://github.com/justmatias/rulepack/commit/0b78362de4d69753c4a8b55a0ac33eec92c89e74))

- **config**: Autoupdate pre-commit hooks ([#688](https://github.com/justmatias/rulepack/pull/688),
  [`3cd6884`](https://github.com/justmatias/rulepack/commit/3cd6884badee78dac56a643b76b7d0ca4189cb30))

- **packs**: Upgrade rule sources
  ([`59f39b8`](https://github.com/justmatias/rulepack/commit/59f39b86ffbed0ddf6bbc13ae08421afe236053c))

### Documentation

- **website**: Animate the landing page to show how checks work
  ([#688](https://github.com/justmatias/rulepack/pull/688),
  [`3cd6884`](https://github.com/justmatias/rulepack/commit/3cd6884badee78dac56a643b76b7d0ca4189cb30))

- **website**: Smooth the landing page theme switch
  ([#692](https://github.com/justmatias/rulepack/pull/692),
  [`0b78362`](https://github.com/justmatias/rulepack/commit/0b78362de4d69753c4a8b55a0ac33eec92c89e74))

### Refactoring

- Align small implementation details across modules
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- Build models once instead of changing them afterwards
  ([#714](https://github.com/justmatias/rulepack/pull/714),
  [`446a3cd`](https://github.com/justmatias/rulepack/commit/446a3cda24692c246cab051021b6584949a35117))

- Define the checks folder and sgconfig file names once
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- Describe model fields and declare defaults the same way
  ([#712](https://github.com/justmatias/rulepack/pull/712),
  [`860401d`](https://github.com/justmatias/rulepack/commit/860401d73f57ba9b37f4161df5cf31916c00a6b5))

- Import the time and contextlib modules ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- Quote names in error messages with repr ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- Remove exports and options that production does not use
  ([#717](https://github.com/justmatias/rulepack/pull/717),
  [`7347bb8`](https://github.com/justmatias/rulepack/commit/7347bb852ae6fe9a0586134a4c12214e4f88ef12))

- Resolve the project root in one place for lint and hooks
  ([#686](https://github.com/justmatias/rulepack/pull/686),
  [`c79a624`](https://github.com/justmatias/rulepack/commit/c79a6243fb37fef50afd2e6c893ffa074f532139))

- Use StrictModel for internal models in every package
  ([#711](https://github.com/justmatias/rulepack/pull/711),
  [`d417cec`](https://github.com/justmatias/rulepack/commit/d417cec911911f77e97d4db260edc96f454762cd))

- Use the same verb for functions that do the same thing
  ([#716](https://github.com/justmatias/rulepack/pull/716),
  [`90406aa`](https://github.com/justmatias/rulepack/commit/90406aae909699caba0cf6478d1af69cccf094c8))

- **cli**: Move write_to_stream next to the other stdout writers
  ([#696](https://github.com/justmatias/rulepack/pull/696),
  [`a4bd1bf`](https://github.com/justmatias/rulepack/commit/a4bd1bfa5e89aa57cd0946312cead2afd215a746))

- **cli**: Name the packs upgrade source argument
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- **cli**: Print one error prefix for every command
  ([#710](https://github.com/justmatias/rulepack/pull/710),
  [`1c802a3`](https://github.com/justmatias/rulepack/commit/1c802a31eb71f8596097b395a8cde0323e525308))

- **cli**: Return results from features instead of logging them
  ([#707](https://github.com/justmatias/rulepack/pull/707),
  [`4a985c8`](https://github.com/justmatias/rulepack/commit/4a985c829fa8098379b9337617c8dff3e8a4bb74))

- **config**: Describe config fields and use default factories
  ([#712](https://github.com/justmatias/rulepack/pull/712),
  [`860401d`](https://github.com/justmatias/rulepack/commit/860401d73f57ba9b37f4161df5cf31916c00a6b5))

- **engine**: Describe the finding line and rule
  ([#712](https://github.com/justmatias/rulepack/pull/712),
  [`860401d`](https://github.com/justmatias/rulepack/commit/860401d73f57ba9b37f4161df5cf31916c00a6b5))

- **engine**: Subclass ToolNotFoundError from OSError
  ([#698](https://github.com/justmatias/rulepack/pull/698),
  [`bec54b8`](https://github.com/justmatias/rulepack/commit/bec54b85ce4b63557846dac335315108977278fc))

- **hook**: Carry the session scope on each project scan
  ([#693](https://github.com/justmatias/rulepack/pull/693),
  [`1b76f1e`](https://github.com/justmatias/rulepack/commit/1b76f1e34e38529c60c6990bee6fdaadad94f98a))

- **hook**: Declare each agent's hook facts in one place
  ([#690](https://github.com/justmatias/rulepack/pull/690),
  [`4a7bc3e`](https://github.com/justmatias/rulepack/commit/4a7bc3ef7c5c52b9f14dc8d84ecad015d18c0fd2))

- **hook**: Describe hook model fields ([#712](https://github.com/justmatias/rulepack/pull/712),
  [`860401d`](https://github.com/justmatias/rulepack/commit/860401d73f57ba9b37f4161df5cf31916c00a6b5))

- **hook**: Drop the unused harness exit code setting
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- **hook**: Enforce the hook deadline through apply_deadline only
  ([#685](https://github.com/justmatias/rulepack/pull/685),
  [`f23f224`](https://github.com/justmatias/rulepack/commit/f23f224fa438b3d2a1a2a96b83568741b834cb3e))

- **hook**: Format project hook files with format_relative_posix
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- **hook**: Give hook events one type ([#706](https://github.com/justmatias/rulepack/pull/706),
  [`7f7c87f`](https://github.com/justmatias/rulepack/commit/7f7c87f4c2c9f763f58e9194ee325560558cedbe))

- **hook**: Replace GitChangeCollector with functions
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

- **lint**: Describe scan result fields ([#712](https://github.com/justmatias/rulepack/pull/712),
  [`860401d`](https://github.com/justmatias/rulepack/commit/860401d73f57ba9b37f4161df5cf31916c00a6b5))

- **lint**: Pass the ast-grep config to the scan step
  ([#687](https://github.com/justmatias/rulepack/pull/687),
  [`0eee43a`](https://github.com/justmatias/rulepack/commit/0eee43ad9ee4c227392eeedad149c3b9104f6cc7))

- **lint**: Pass the sgconfig to the scan step, not through LintRun
  ([#687](https://github.com/justmatias/rulepack/pull/687),
  [`0eee43a`](https://github.com/justmatias/rulepack/commit/0eee43ad9ee4c227392eeedad149c3b9104f6cc7))

- **lint**: Raise LintError when listing changed files fails
  ([#702](https://github.com/justmatias/rulepack/pull/702),
  [`f977b44`](https://github.com/justmatias/rulepack/commit/f977b4464361dccc8ac30f8d4599394c41f2246e))

- **lint**: Replace OutputFormat with a boolean
  ([#708](https://github.com/justmatias/rulepack/pull/708),
  [`0ea941c`](https://github.com/justmatias/rulepack/commit/0ea941c4ac3689f7cb06222f858b727b71c99bc9))

- **packs**: Describe pack model fields ([#712](https://github.com/justmatias/rulepack/pull/712),
  [`860401d`](https://github.com/justmatias/rulepack/commit/860401d73f57ba9b37f4161df5cf31916c00a6b5))

- **packs**: Keep rule test path containment inside packs
  ([#689](https://github.com/justmatias/rulepack/pull/689),
  [`4bda2a1`](https://github.com/justmatias/rulepack/commit/4bda2a115b4656b4277024c91cef592498df2f36))

- **packs**: Read the source git environment in settings
  ([#722](https://github.com/justmatias/rulepack/pull/722),
  [`0e59037`](https://github.com/justmatias/rulepack/commit/0e5903730843480ac125fcf62fe40d8d9bf1ffd8))

- **packs**: Render upgrade output in the CLI
  ([#704](https://github.com/justmatias/rulepack/pull/704),
  [`1330d59`](https://github.com/justmatias/rulepack/commit/1330d5900bb17b5d24106557eafaf17804302233))

- **packs**: Resolve source pins through one function
  ([#713](https://github.com/justmatias/rulepack/pull/713),
  [`021c8b9`](https://github.com/justmatias/rulepack/commit/021c8b96269244a8901251b8c7416a3a541fc513))

- **rules**: Describe rule model fields ([#712](https://github.com/justmatias/rulepack/pull/712),
  [`860401d`](https://github.com/justmatias/rulepack/commit/860401d73f57ba9b37f4161df5cf31916c00a6b5))

- **utils**: Declare MonotonicClock with a type statement
  ([#718](https://github.com/justmatias/rulepack/pull/718),
  [`bd023d8`](https://github.com/justmatias/rulepack/commit/bd023d8136589d69f79d83df56fadcd3aad9658c))

### Testing

- Delete stale and duplicate tests and fix weak ones
  ([#720](https://github.com/justmatias/rulepack/pull/720),
  [`565c628`](https://github.com/justmatias/rulepack/commit/565c62807427b271a92ebf79f47143e98c8ab867))

- Delete stale tests and unused fixtures, and fail on new ones
  ([#720](https://github.com/justmatias/rulepack/pull/720),
  [`565c628`](https://github.com/justmatias/rulepack/commit/565c62807427b271a92ebf79f47143e98c8ab867))

- Delete unused fixtures and fail on new ones
  ([#720](https://github.com/justmatias/rulepack/pull/720),
  [`565c628`](https://github.com/justmatias/rulepack/commit/565c62807427b271a92ebf79f47143e98c8ab867))

- Isolate the home folder in every test ([#721](https://github.com/justmatias/rulepack/pull/721),
  [`2fc8c29`](https://github.com/justmatias/rulepack/commit/2fc8c29723cc517ad0c1153dc41bb666dd184beb))

- Keep CLI tests and helpers inside tests/cli
  ([#724](https://github.com/justmatias/rulepack/pull/724),
  [`a1f4e11`](https://github.com/justmatias/rulepack/commit/a1f4e118decd46dff214120004f84c5c0537127e))

- Mirror package modules in tests and check layout in CI
  ([#723](https://github.com/justmatias/rulepack/pull/723),
  [`163011c`](https://github.com/justmatias/rulepack/commit/163011c8fd58a86f52648c18f43934f42b31d3ef))

- Patch through action fixtures in every test
  ([#719](https://github.com/justmatias/rulepack/pull/719),
  [`9a842ad`](https://github.com/justmatias/rulepack/commit/9a842ad4aae923624e818c9ecad013c9d578b0c4))

- **packs**: Match the failed fetch without Git's wording
  ([#715](https://github.com/justmatias/rulepack/pull/715),
  [`398792f`](https://github.com/justmatias/rulepack/commit/398792f39ee72fde558cd8b2dd3c565daf5b0f0f))


## v0.54.3 (2026-12-23)

### Chores

- **deps**: Bump astro from 7.5.1 to 7.5.2 in /website
  ([#637](https://github.com/justmatias/rulepack/pull/637),
  [`4f6c0b5`](https://github.com/justmatias/rulepack/commit/4f6c0b56608345a332290edc7c05d4eca2e113f3))

- **deps**: Bump hypothesis, pyyaml, types-pyyaml and wcmatch
  ([#637](https://github.com/justmatias/rulepack/pull/637),
  [`4f6c0b5`](https://github.com/justmatias/rulepack/commit/4f6c0b56608345a332290edc7c05d4eca2e113f3))

- **deps**: Bump Python and website dependencies
  ([#637](https://github.com/justmatias/rulepack/pull/637),
  [`4f6c0b5`](https://github.com/justmatias/rulepack/commit/4f6c0b56608345a332290edc7c05d4eca2e113f3))

### Continuous Integration

- Bump the rulepack upgrade action to v0.54.2
  ([#639](https://github.com/justmatias/rulepack/pull/639),
  [`5190422`](https://github.com/justmatias/rulepack/commit/51904227343b9250e275188e1ed6cd8f145c8ab2))

- Keep the rule test hook line short enough for hookpin
  ([#637](https://github.com/justmatias/rulepack/pull/637),
  [`4f6c0b5`](https://github.com/justmatias/rulepack/commit/4f6c0b56608345a332290edc7c05d4eca2e113f3))

### Performance Improvements

- **settings**: Read environment settings without pydantic-settings
  ([#638](https://github.com/justmatias/rulepack/pull/638),
  [`3f44830`](https://github.com/justmatias/rulepack/commit/3f448306459c3be690a017a9491ae501ac4593b7))


## v0.54.2 (2026-12-23)

### Performance Improvements

- **cli**: Keep one table of commands in the commands package
  ([#629](https://github.com/justmatias/rulepack/pull/629),
  [`8fd1913`](https://github.com/justmatias/rulepack/commit/8fd191388b09ed2f849659201e6ec182676abcaa))

- **cli**: Load only the command being run ([#629](https://github.com/justmatias/rulepack/pull/629),
  [`8fd1913`](https://github.com/justmatias/rulepack/commit/8fd191388b09ed2f849659201e6ec182676abcaa))


## v0.54.1 (2026-12-23)

### Bug Fixes

- **hook**: Keep history for unchecked files and speed up stop
  ([#628](https://github.com/justmatias/rulepack/pull/628),
  [`3bada97`](https://github.com/justmatias/rulepack/commit/3bada978e183b924d8b305030f13f9497d886f86))

### Documentation

- Match init, lint and upgrade docs to current behavior
  ([#627](https://github.com/justmatias/rulepack/pull/627),
  [`98587cd`](https://github.com/justmatias/rulepack/commit/98587cd84dafed410ca906971525aa771f0ceda9))

### Performance Improvements

- **lint**: Run ast-grep once for targeted text scans
  ([#630](https://github.com/justmatias/rulepack/pull/630),
  [`5660580`](https://github.com/justmatias/rulepack/commit/5660580ca06c6b2b34224245d8c1d0281299bf63))

### Refactoring

- Remove over-general helpers in hook, verify and init
  ([#626](https://github.com/justmatias/rulepack/pull/626),
  [`9438677`](https://github.com/justmatias/rulepack/commit/94386773b6ca27aad6f6c34d0635d2225ef2e251))

- **hook**: Pass scanned files beside the scan result
  ([#626](https://github.com/justmatias/rulepack/pull/626),
  [`9438677`](https://github.com/justmatias/rulepack/commit/94386773b6ca27aad6f6c34d0635d2225ef2e251))

- **init**: Write starter files directly ([#626](https://github.com/justmatias/rulepack/pull/626),
  [`9438677`](https://github.com/justmatias/rulepack/commit/94386773b6ca27aad6f6c34d0635d2225ef2e251))

- **verify**: Inline the rule test reader into example coverage
  ([#626](https://github.com/justmatias/rulepack/pull/626),
  [`9438677`](https://github.com/justmatias/rulepack/commit/94386773b6ca27aad6f6c34d0635d2225ef2e251))


## v0.54.0 (2026-12-23)

### Features

- **hook**: Print one line per finding in hook reports
  ([#625](https://github.com/justmatias/rulepack/pull/625),
  [`bb2488f`](https://github.com/justmatias/rulepack/commit/bb2488fcf5ed0f17989fdd5c3a2398b780905a1b))


## v0.53.2 (2026-12-23)

### Bug Fixes

- **packs**: Restore version-tag upgrades and collapse lock planning
  ([#624](https://github.com/justmatias/rulepack/pull/624),
  [`3cb2344`](https://github.com/justmatias/rulepack/commit/3cb234448d149fc9d9024ba9f4968be930585908))

### Continuous Integration

- Remove automated latency regression reporter
  ([#623](https://github.com/justmatias/rulepack/pull/623),
  [`b747afb`](https://github.com/justmatias/rulepack/commit/b747afb7e3949bb371a9f3ff9edf46774084bbfc))


## v0.53.1 (2026-12-23)

### Bug Fixes

- **packs**: Format configured git timeout on expiration
  ([#610](https://github.com/justmatias/rulepack/pull/610),
  [`2417845`](https://github.com/justmatias/rulepack/commit/2417845ae2ab8b773981ce2160074fe40d353b6c))

- **utils**: Capture git output in files only for pack fetching
  ([#610](https://github.com/justmatias/rulepack/pull/610),
  [`2417845`](https://github.com/justmatias/rulepack/commit/2417845ae2ab8b773981ce2160074fe40d353b6c))

### Documentation

- Point shared low-level helpers at utils ([#610](https://github.com/justmatias/rulepack/pull/610),
  [`2417845`](https://github.com/justmatias/rulepack/commit/2417845ae2ab8b773981ce2160074fe40d353b6c))

### Refactoring

- **rules**: Reuse format_relative_posix for rule origins
  ([#610](https://github.com/justmatias/rulepack/pull/610),
  [`2417845`](https://github.com/justmatias/rulepack/commit/2417845ae2ab8b773981ce2160074fe40d353b6c))

- **utils**: Consolidate git, text, path, and io helpers
  ([#610](https://github.com/justmatias/rulepack/pull/610),
  [`2417845`](https://github.com/justmatias/rulepack/commit/2417845ae2ab8b773981ce2160074fe40d353b6c))


## v0.53.0 (2026-12-23)

### Bug Fixes

- **cli**: Report ast-grep errors from packs validate and rulepack test
  ([#599](https://github.com/justmatias/rulepack/pull/599),
  [`b2b2500`](https://github.com/justmatias/rulepack/commit/b2b25009b5df7321e36054a094e5a6d191980f22))

- **engine**: Follow validated symlinks in ast-grep test
  ([#599](https://github.com/justmatias/rulepack/pull/599),
  [`b2b2500`](https://github.com/justmatias/rulepack/commit/b2b25009b5df7321e36054a094e5a6d191980f22))

- **verify**: Address PR #599 review findings
  ([#599](https://github.com/justmatias/rulepack/pull/599),
  [`b2b2500`](https://github.com/justmatias/rulepack/commit/b2b25009b5df7321e36054a094e5a6d191980f22))

### Chores

- **packs**: Upgrade rule sources ([#599](https://github.com/justmatias/rulepack/pull/599),
  [`b2b2500`](https://github.com/justmatias/rulepack/commit/b2b25009b5df7321e36054a094e5a6d191980f22))

### Features

- **cli**: Run pack examples in validate and restore rulepack test
  ([#599](https://github.com/justmatias/rulepack/pull/599),
  [`b2b2500`](https://github.com/justmatias/rulepack/commit/b2b25009b5df7321e36054a094e5a6d191980f22))

### Refactoring

- **tests**: Remove fixture suppressions and group test CLI suite
  ([#599](https://github.com/justmatias/rulepack/pull/599),
  [`b2b2500`](https://github.com/justmatias/rulepack/commit/b2b25009b5df7321e36054a094e5a6d191980f22))

- **verify**: Simplify the rule test runner
  ([#599](https://github.com/justmatias/rulepack/pull/599),
  [`b2b2500`](https://github.com/justmatias/rulepack/commit/b2b25009b5df7321e36054a094e5a6d191980f22))


## v0.52.0 (2026-12-23)

### Bug Fixes

- Resolve lint, unref, pylint, and 100% coverage
  ([#608](https://github.com/justmatias/rulepack/pull/608),
  [`9326347`](https://github.com/justmatias/rulepack/commit/9326347dc99bb127bc2ad4e832be2690091e0989))

- Satisfy rulepack lint checks ([#608](https://github.com/justmatias/rulepack/pull/608),
  [`9326347`](https://github.com/justmatias/rulepack/commit/9326347dc99bb127bc2ad4e832be2690091e0989))

- **hook**: Match occurrences once and save only delivered findings
  ([#601](https://github.com/justmatias/rulepack/pull/601),
  [`d950c11`](https://github.com/justmatias/rulepack/commit/d950c11590244c0a0cb65704b231b98931b3f23b))

- **rules**: Import when PyYAML has no libyaml
  ([#613](https://github.com/justmatias/rulepack/pull/613),
  [`4c519ac`](https://github.com/justmatias/rulepack/commit/4c519ac9bddb9a1328baafe1b4617f711b9cd6b4))

- **test**: Remove unused UnconfirmedRun fixture from init conftest
  ([#608](https://github.com/justmatias/rulepack/pull/608),
  [`9326347`](https://github.com/justmatias/rulepack/commit/9326347dc99bb127bc2ad4e832be2690091e0989))

### Build System

- **release**: Point version pins at the moved docs pages
  ([#621](https://github.com/justmatias/rulepack/pull/621),
  [`7c511a2`](https://github.com/justmatias/rulepack/commit/7c511a20d059e5eed3cb6376eef31c4eb4904acb))

### Chores

- **config**: Autoupdate pre-commit hooks ([#613](https://github.com/justmatias/rulepack/pull/613),
  [`4c519ac`](https://github.com/justmatias/rulepack/commit/4c519ac9bddb9a1328baafe1b4617f711b9cd6b4))

- **config**: Autoupdate pre-commit hooks ([#612](https://github.com/justmatias/rulepack/pull/612),
  [`61628c4`](https://github.com/justmatias/rulepack/commit/61628c431ab2ef510fc4ef2bd36e4d43c35b0dec))

- **packs**: Upgrade rule sources ([#601](https://github.com/justmatias/rulepack/pull/601),
  [`d950c11`](https://github.com/justmatias/rulepack/commit/d950c11590244c0a0cb65704b231b98931b3f23b))

- **packs**: Upgrade rule sources ([#613](https://github.com/justmatias/rulepack/pull/613),
  [`4c519ac`](https://github.com/justmatias/rulepack/commit/4c519ac9bddb9a1328baafe1b4617f711b9cd6b4))

- **packs**: Upgrade rule sources ([#621](https://github.com/justmatias/rulepack/pull/621),
  [`7c511a2`](https://github.com/justmatias/rulepack/commit/7c511a20d059e5eed3cb6376eef31c4eb4904acb))

### Continuous Integration

- Stop a missing macOS runner from blocking releases
  ([#622](https://github.com/justmatias/rulepack/pull/622),
  [`9a67975`](https://github.com/justmatias/rulepack/commit/9a679758c49fb4d684ce3795da36a7f196367883))

### Documentation

- **website**: Align CLI docs with simplified commands from #608
  ([#615](https://github.com/justmatias/rulepack/pull/615),
  [`9d14ca1`](https://github.com/justmatias/rulepack/commit/9d14ca19abd083e8d5fa13a9f0370d045140bc79))

- **website**: Restructure docs and redesign landing UI
  ([#614](https://github.com/justmatias/rulepack/pull/614),
  [`37d107b`](https://github.com/justmatias/rulepack/commit/37d107b4d8ded27db5e5e23f06ca8d08a7cbcbf0))

### Features

- Simplify lint, packs, config, and init ([#608](https://github.com/justmatias/rulepack/pull/608),
  [`9326347`](https://github.com/justmatias/rulepack/commit/9326347dc99bb127bc2ad4e832be2690091e0989))

- **lint**: Require explicit timeout on subprocess.run calls
  ([#612](https://github.com/justmatias/rulepack/pull/612),
  [`61628c4`](https://github.com/justmatias/rulepack/commit/61628c431ab2ef510fc4ef2bd36e4d43c35b0dec))

- **rules**: Add require-subprocess-timeout check
  ([#612](https://github.com/justmatias/rulepack/pull/612),
  [`61628c4`](https://github.com/justmatias/rulepack/commit/61628c431ab2ef510fc4ef2bd36e4d43c35b0dec))

### Performance Improvements

- Speed up scans and compact lint JSON output
  ([#613](https://github.com/justmatias/rulepack/pull/613),
  [`4c519ac`](https://github.com/justmatias/rulepack/commit/4c519ac9bddb9a1328baafe1b4617f711b9cd6b4))

### Refactoring

- **hook**: Define PreparedDelivery before its user
  ([#601](https://github.com/justmatias/rulepack/pull/601),
  [`d950c11`](https://github.com/justmatias/rulepack/commit/d950c11590244c0a0cb65704b231b98931b3f23b))

- **hook**: Reduce reconciliation to one list of occurrences
  ([#601](https://github.com/justmatias/rulepack/pull/601),
  [`d950c11`](https://github.com/justmatias/rulepack/commit/d950c11590244c0a0cb65704b231b98931b3f23b))

- **hook**: Require omitted findings when finalizing state
  ([#601](https://github.com/justmatias/rulepack/pull/601),
  [`d950c11`](https://github.com/justmatias/rulepack/commit/d950c11590244c0a0cb65704b231b98931b3f23b))

- **hook**: Skip omitted groups when finalizing state
  ([#601](https://github.com/justmatias/rulepack/pull/601),
  [`d950c11`](https://github.com/justmatias/rulepack/commit/d950c11590244c0a0cb65704b231b98931b3f23b))

- **lint**: Fold the single-pass scan into the scan step
  ([#613](https://github.com/justmatias/rulepack/pull/613),
  [`4c519ac`](https://github.com/justmatias/rulepack/commit/4c519ac9bddb9a1328baafe1b4617f711b9cd6b4))

- **utils**: Move TOML formatting helpers into rulepack.utils.toml
  ([#608](https://github.com/justmatias/rulepack/pull/608),
  [`9326347`](https://github.com/justmatias/rulepack/commit/9326347dc99bb127bc2ad4e832be2690091e0989))

### Testing

- **hook**: Reuse scan_session and assert starting state
  ([#601](https://github.com/justmatias/rulepack/pull/601),
  [`d950c11`](https://github.com/justmatias/rulepack/commit/d950c11590244c0a0cb65704b231b98931b3f23b))

- **lint**: Cover the single ast-grep pass and a crashed batch
  ([#613](https://github.com/justmatias/rulepack/pull/613),
  [`4c519ac`](https://github.com/justmatias/rulepack/commit/4c519ac9bddb9a1328baafe1b4617f711b9cd6b4))


## v0.51.0 (2026-12-22)

### Features

- **hook**: Drop --notes and simplify budget formatting
  ([#606](https://github.com/justmatias/rulepack/pull/606),
  [`5e1d115`](https://github.com/justmatias/rulepack/commit/5e1d1152147e9871b6c9fec4774755fa6b81456b))


## v0.50.1 (2026-12-22)

### Bug Fixes

- **cli**: Print the upgrade header only on dry-run
  ([#602](https://github.com/justmatias/rulepack/pull/602),
  [`762bc4e`](https://github.com/justmatias/rulepack/commit/762bc4ef8d71dd2dd213bbd0338156668d71d369))

### Testing

- **packs**: Reuse read_selection_files for selection snapshots
  ([#604](https://github.com/justmatias/rulepack/pull/604),
  [`aa1e5ec`](https://github.com/justmatias/rulepack/commit/aa1e5ecf0d9419a1ca43a8d2fe6ed3f8c7b01aa1))


## v0.50.0 (2026-12-22)

### Features

- **cli**: Improve plain-text pack list and upgrade output
  ([#600](https://github.com/justmatias/rulepack/pull/600),
  [`8e7c91b`](https://github.com/justmatias/rulepack/commit/8e7c91b50c0a22e3048741a805907a6de49266d5))


## v0.49.2 (2026-12-22)

### Bug Fixes

- **hook**: Keep session state and its lock in a per-user directory
  ([#598](https://github.com/justmatias/rulepack/pull/598),
  [`a21bc17`](https://github.com/justmatias/rulepack/commit/a21bc1735abfc4601102f168b4083c63d23c50a0))


## v0.49.1 (2026-12-22)

### Bug Fixes

- **engine**: Batch large file selections under the argv limit
  ([#596](https://github.com/justmatias/rulepack/pull/596),
  [`6f90383`](https://github.com/justmatias/rulepack/commit/6f90383037fe96850172592a3e0aceec73e6ad46))

### Refactoring

- **engine**: Model ast-grep scan as AstGrepScan class
  ([#596](https://github.com/justmatias/rulepack/pull/596),
  [`6f90383`](https://github.com/justmatias/rulepack/commit/6f90383037fe96850172592a3e0aceec73e6ad46))

- **engine**: Split run into process, scan, and inspection
  ([#596](https://github.com/justmatias/rulepack/pull/596),
  [`6f90383`](https://github.com/justmatias/rulepack/commit/6f90383037fe96850172592a3e0aceec73e6ad46))

### Testing

- **engine**: Move batching test helpers into fixtures
  ([#596](https://github.com/justmatias/rulepack/pull/596),
  [`6f90383`](https://github.com/justmatias/rulepack/commit/6f90383037fe96850172592a3e0aceec73e6ad46))

- **hook**: Verify config and pack freshness
  ([#597](https://github.com/justmatias/rulepack/pull/597),
  [`786ed47`](https://github.com/justmatias/rulepack/commit/786ed4743842eb676419a4e1a1cc13d1d2d548e5))


## v0.49.0 (2026-12-21)

### Bug Fixes

- **hook**: Treat invalid UTF-8 session state as malformed JSON
  ([#595](https://github.com/justmatias/rulepack/pull/595),
  [`dd16f02`](https://github.com/justmatias/rulepack/commit/dd16f02c43b840bb8f6414290077982b55533700))

### Features

- **hook**: Diagnose agent hook setup with rulepack hook doctor
  ([#523](https://github.com/justmatias/rulepack/pull/523),
  [`fb5b0cb`](https://github.com/justmatias/rulepack/commit/fb5b0cb54a73dce968108c8d9ae069b6df665a71))


## v0.48.2 (2026-12-21)

### Bug Fixes

- **engine**: Batch large file selections under the argv limit
  ([#527](https://github.com/justmatias/rulepack/pull/527),
  [`c17d4fb`](https://github.com/justmatias/rulepack/commit/c17d4fbef204e0e840b094af34b7ea5e083277e0))


## v0.48.1 (2026-12-21)

### Bug Fixes

- **engine**: Retain scan inputs on unreliable inspection traces
  ([#586](https://github.com/justmatias/rulepack/pull/586),
  [`6224798`](https://github.com/justmatias/rulepack/commit/622479830b95eb131418e7234adc77d638781472))

- **hook**: Apply the scan deadline to Git discovery
  ([#588](https://github.com/justmatias/rulepack/pull/588),
  [`8bd3304`](https://github.com/justmatias/rulepack/commit/8bd330481cb1427697a8d14d299c1f95dd99f73d))

- **lint**: Cover all rule readers with the YAML loader check
  ([#585](https://github.com/justmatias/rulepack/pull/585),
  [`53b6aac`](https://github.com/justmatias/rulepack/commit/53b6aac37005d7ecb4c1a757af9810690fca8292))

- **lint**: Preserve selected SARIF inputs during cleanup
  ([#589](https://github.com/justmatias/rulepack/pull/589),
  [`02c2dc2`](https://github.com/justmatias/rulepack/commit/02c2dc23f4bf577430d6e74cdfc9f1946d6dc256))

- **packs**: Handle malformed YAML as a configuration error
  ([#587](https://github.com/justmatias/rulepack/pull/587),
  [`3824430`](https://github.com/justmatias/rulepack/commit/38244303a4abc64f6b43202e2a1c39a44fa29932))

### Chores

- **config**: Autoupdate pre-commit hooks ([#587](https://github.com/justmatias/rulepack/pull/587),
  [`3824430`](https://github.com/justmatias/rulepack/commit/38244303a4abc64f6b43202e2a1c39a44fa29932))

- **config**: Autoupdate pre-commit hooks ([#586](https://github.com/justmatias/rulepack/pull/586),
  [`6224798`](https://github.com/justmatias/rulepack/commit/622479830b95eb131418e7234adc77d638781472))

- **config**: Autoupdate pre-commit hooks ([#585](https://github.com/justmatias/rulepack/pull/585),
  [`53b6aac`](https://github.com/justmatias/rulepack/commit/53b6aac37005d7ecb4c1a757af9810690fca8292))

- **config**: Autoupdate pre-commit hooks ([#588](https://github.com/justmatias/rulepack/pull/588),
  [`8bd3304`](https://github.com/justmatias/rulepack/commit/8bd330481cb1427697a8d14d299c1f95dd99f73d))

- **config**: Autoupdate pre-commit hooks ([#589](https://github.com/justmatias/rulepack/pull/589),
  [`02c2dc2`](https://github.com/justmatias/rulepack/commit/02c2dc23f4bf577430d6e74cdfc9f1946d6dc256))

- **config**: Autoupdate pre-commit hooks ([#593](https://github.com/justmatias/rulepack/pull/593),
  [`2c8a7ce`](https://github.com/justmatias/rulepack/commit/2c8a7ce24811aa2a2dd23e168e4e2a6c6f4760d0))

- **config**: Autoupdate pre-commit hooks ([#584](https://github.com/justmatias/rulepack/pull/584),
  [`2e3da9b`](https://github.com/justmatias/rulepack/commit/2e3da9b7fcd1691e2b1d2fc320bf3b0cea199fc0))

- **packs**: Upgrade rule sources ([#580](https://github.com/justmatias/rulepack/pull/580),
  [`ffd6f08`](https://github.com/justmatias/rulepack/commit/ffd6f08296b6d4899a8cd9bca694f8ae6507c18e))

### Continuous Integration

- Cap every job at 30 minutes ([#581](https://github.com/justmatias/rulepack/pull/581),
  [`037e596`](https://github.com/justmatias/rulepack/commit/037e596848494849ca1c01c27cc6d94adada12a0))

- Cap job runtime, pin audit and publish tools, skip fork SARIF upload
  ([#581](https://github.com/justmatias/rulepack/pull/581),
  [`037e596`](https://github.com/justmatias/rulepack/commit/037e596848494849ca1c01c27cc6d94adada12a0))

- Pin pip-audit and twine in dependency groups
  ([#581](https://github.com/justmatias/rulepack/pull/581),
  [`037e596`](https://github.com/justmatias/rulepack/commit/037e596848494849ca1c01c27cc6d94adada12a0))

- Skip the SARIF upload on fork pull requests
  ([#581](https://github.com/justmatias/rulepack/pull/581),
  [`037e596`](https://github.com/justmatias/rulepack/commit/037e596848494849ca1c01c27cc6d94adada12a0))

### Documentation

- Correct hook failure and personal-rule coverage
  ([#529](https://github.com/justmatias/rulepack/pull/529),
  [`7ead69b`](https://github.com/justmatias/rulepack/commit/7ead69babf155058b3ffe0792e14f2a5def1bed6))

- Divide guidance between instructions and checks
  ([#529](https://github.com/justmatias/rulepack/pull/529),
  [`7ead69b`](https://github.com/justmatias/rulepack/commit/7ead69babf155058b3ffe0792e14f2a5def1bed6))

### Refactoring

- Remove unneeded comments and test re-exports
  ([#579](https://github.com/justmatias/rulepack/pull/579),
  [`59bff17`](https://github.com/justmatias/rulepack/commit/59bff1788f4d054a077fe25d3679e48cae74216b))

- **cli**: Accept positional lint paths ([#593](https://github.com/justmatias/rulepack/pull/593),
  [`2c8a7ce`](https://github.com/justmatias/rulepack/commit/2c8a7ce24811aa2a2dd23e168e4e2a6c6f4760d0))

- **cli**: Accept positional lint paths ([#584](https://github.com/justmatias/rulepack/pull/584),
  [`2e3da9b`](https://github.com/justmatias/rulepack/commit/2e3da9b7fcd1691e2b1d2fc320bf3b0cea199fc0))

- **cli**: Complete the Typer migration ([#593](https://github.com/justmatias/rulepack/pull/593),
  [`2c8a7ce`](https://github.com/justmatias/rulepack/commit/2c8a7ce24811aa2a2dd23e168e4e2a6c6f4760d0))

- **cli**: Complete the Typer migration ([#584](https://github.com/justmatias/rulepack/pull/584),
  [`2e3da9b`](https://github.com/justmatias/rulepack/commit/2e3da9b7fcd1691e2b1d2fc320bf3b0cea199fc0))

- **cli**: Parse init and config commands with typer
  ([#580](https://github.com/justmatias/rulepack/pull/580),
  [`ffd6f08`](https://github.com/justmatias/rulepack/commit/ffd6f08296b6d4899a8cd9bca694f8ae6507c18e))

- **cli**: Parse packs commands with typer ([#583](https://github.com/justmatias/rulepack/pull/583),
  [`49265fc`](https://github.com/justmatias/rulepack/commit/49265fc07a85ba2bbf348a8eec8da65a0e1a9f10))

- **cli**: Parse the lint command with typer
  ([#582](https://github.com/justmatias/rulepack/pull/582),
  [`ed88428`](https://github.com/justmatias/rulepack/commit/ed8842820c447f6f5bc4afcd6f5d0c33a0c497f5))

- **cli**: Remove unused argparse output helper
  ([#587](https://github.com/justmatias/rulepack/pull/587),
  [`3824430`](https://github.com/justmatias/rulepack/commit/38244303a4abc64f6b43202e2a1c39a44fa29932))

- **cli**: Remove unused argparse output helper
  ([#586](https://github.com/justmatias/rulepack/pull/586),
  [`6224798`](https://github.com/justmatias/rulepack/commit/622479830b95eb131418e7234adc77d638781472))

- **cli**: Remove unused argparse output helper
  ([#585](https://github.com/justmatias/rulepack/pull/585),
  [`53b6aac`](https://github.com/justmatias/rulepack/commit/53b6aac37005d7ecb4c1a757af9810690fca8292))

- **cli**: Remove unused argparse output helper
  ([#588](https://github.com/justmatias/rulepack/pull/588),
  [`8bd3304`](https://github.com/justmatias/rulepack/commit/8bd330481cb1427697a8d14d299c1f95dd99f73d))

- **cli**: Remove unused argparse output helper
  ([#589](https://github.com/justmatias/rulepack/pull/589),
  [`02c2dc2`](https://github.com/justmatias/rulepack/commit/02c2dc23f4bf577430d6e74cdfc9f1946d6dc256))

- **hook**: Remove the test-only max_delivered limit
  ([#593](https://github.com/justmatias/rulepack/pull/593),
  [`2c8a7ce`](https://github.com/justmatias/rulepack/commit/2c8a7ce24811aa2a2dd23e168e4e2a6c6f4760d0))


## v0.48.0 (2026-12-20)

### Bug Fixes

- **hook**: Attribute every line a session change touches
  ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

- **hook**: Honor the deadline during Git attribution
  ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

- **hook**: Keep session attribution consistent across Git settings
  ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

### Chores

- **packs**: Upgrade rule sources ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

### Features

- **hook**: Report only findings the agent's session introduced
  ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

### Refactoring

- **hook**: Order fallback files with a boolean flag
  ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

- **hook**: Simplify finding attribution ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

- **hook**: Use a dataclass for Git collection
  ([#524](https://github.com/justmatias/rulepack/pull/524),
  [`4a53356`](https://github.com/justmatias/rulepack/commit/4a53356852fa8a0ee6d21b949d3ffc896c130285))

### Testing

- **packs**: Reuse add_team_pack in the add interruption test
  ([#567](https://github.com/justmatias/rulepack/pull/567),
  [`23aa412`](https://github.com/justmatias/rulepack/commit/23aa41281d854ad9ba0342bab0cbdff7548881bf))

- **packs**: Scope the rename interruption to one command
  ([#567](https://github.com/justmatias/rulepack/pull/567),
  [`23aa412`](https://github.com/justmatias/rulepack/commit/23aa41281d854ad9ba0342bab0cbdff7548881bf))

- **packs**: Verify pack commands converge after an interrupted write
  ([#567](https://github.com/justmatias/rulepack/pull/567),
  [`23aa412`](https://github.com/justmatias/rulepack/commit/23aa41281d854ad9ba0342bab0cbdff7548881bf))

- **packs**: Verify selection converges after an interrupted write
  ([#567](https://github.com/justmatias/rulepack/pull/567),
  [`23aa412`](https://github.com/justmatias/rulepack/commit/23aa41281d854ad9ba0342bab0cbdff7548881bf))

- **packs**: Verify upgrade converges after an interrupted lock write
  ([#567](https://github.com/justmatias/rulepack/pull/567),
  [`23aa412`](https://github.com/justmatias/rulepack/commit/23aa41281d854ad9ba0342bab0cbdff7548881bf))


## v0.47.0 (2026-12-19)

### Bug Fixes

- **engine**: End ast-grep options before inspected file paths
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **engine**: Keep every file when --inspect file lines change format
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **lint**: Clear stale SARIF before config open fails
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **rules**: Keep files ast-grep maps beyond their extension
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **rules**: Pass ast-grep relative paths when inspecting files
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

### Build System

- **deps**: Cap ast-grep-cli below 0.52 ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

### Continuous Integration

- **deps**: Update uv requirements only when a release falls outside
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

### Features

- **config**: Remove [scan].extensions ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

### Performance Improvements

- **hook**: Lint in the hook process instead of a worker
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

### Refactoring

- **config**: Drop [scan].extensions removal tombstone
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **engine**: Parse --inspect lines by key instead of regex
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **engine**: Trust the ast-grep --inspect trace format
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **hook**: Set the hook's log level once instead of per scan
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **rules**: Ask ast-grep which targeted files a rule applies to
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **rules**: Let ast-grep decide which targeted files to scan
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

- **rules**: Simplify the rule-language extension filter
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))

### Testing

- **hook**: Prove post-edit skips the worker for non-matching files
  ([#558](https://github.com/justmatias/rulepack/pull/558),
  [`a7c7e78`](https://github.com/justmatias/rulepack/commit/a7c7e78681a7f1c68506261d76c7c0c6c16b0719))


## v0.46.0 (2026-12-19)

### Chores

- **packs**: Upgrade rule sources ([#564](https://github.com/justmatias/rulepack/pull/564),
  [`ec90e9d`](https://github.com/justmatias/rulepack/commit/ec90e9d0f92292b2f9a66e8f742b625bcbc14fa6))

### Features

- **lint**: Enforce a single pack builder with a local ast-grep rule
  ([#565](https://github.com/justmatias/rulepack/pull/565),
  [`35ee558`](https://github.com/justmatias/rulepack/commit/35ee55877a141a0486f4144a0fd3837505891f05))

### Testing

- **hook**: Apply hook target files through action fixtures
  ([#564](https://github.com/justmatias/rulepack/pull/564),
  [`ec90e9d`](https://github.com/justmatias/rulepack/commit/ec90e9d0f92292b2f9a66e8f742b625bcbc14fa6))

- **hook**: Write the two-warning target through an action fixture
  ([#564](https://github.com/justmatias/rulepack/pull/564),
  [`ec90e9d`](https://github.com/justmatias/rulepack/commit/ec90e9d0f92292b2f9a66e8f742b625bcbc14fa6))

- **hook**: Write the violating target through an action fixture
  ([#564](https://github.com/justmatias/rulepack/pull/564),
  [`ec90e9d`](https://github.com/justmatias/rulepack/commit/ec90e9d0f92292b2f9a66e8f742b625bcbc14fa6))


## v0.45.0 (2026-12-19)

### Documentation

- **hooks**: Keep agent timeout above the fixed budget
  ([#557](https://github.com/justmatias/rulepack/pull/557),
  [`9c233e3`](https://github.com/justmatias/rulepack/commit/9c233e3192d9daabfdfba08585645b34e3bc7ed3))

### Features

- **hooks**: Replace [hooks].timeout with a fixed budget
  ([#557](https://github.com/justmatias/rulepack/pull/557),
  [`9c233e3`](https://github.com/justmatias/rulepack/commit/9c233e3192d9daabfdfba08585645b34e3bc7ed3))


## v0.44.0 (2026-12-18)

### Documentation

- Align README with hooks and packs validate behavior
  ([#555](https://github.com/justmatias/rulepack/pull/555),
  [`2db5619`](https://github.com/justmatias/rulepack/commit/2db5619d571674c0ee098975d4f9a01169f977ed))

### Features

- **packs**: Remove packs update in favor of upgrade
  ([#556](https://github.com/justmatias/rulepack/pull/556),
  [`adbe101`](https://github.com/justmatias/rulepack/commit/adbe10124fae8a506fdab48a26a2feccfb446f93))


## v0.43.0 (2026-12-18)

### Features

- **cli**: Make init only create the config
  ([#554](https://github.com/justmatias/rulepack/pull/554),
  [`beee3f3`](https://github.com/justmatias/rulepack/commit/beee3f3fed4074d9cb29baf6138c06cdfc4e1a78))

- **lint**: Remove --staged ([#553](https://github.com/justmatias/rulepack/pull/553),
  [`a5340f4`](https://github.com/justmatias/rulepack/commit/a5340f426d4c209326ba4c7bf91304111d2023fd))


## v0.42.0 (2026-12-18)

### Features

- **lint**: Remove --json-details and include ranges in --json
  ([#552](https://github.com/justmatias/rulepack/pull/552),
  [`4d9ee4a`](https://github.com/justmatias/rulepack/commit/4d9ee4ab33d6201e667f171b02e025cc9141f8eb))


## v0.41.0 (2026-12-18)

### Features

- **config**: Always require examples for exported checks
  ([#551](https://github.com/justmatias/rulepack/pull/551),
  [`1a28caf`](https://github.com/justmatias/rulepack/commit/1a28cafe0f98693dabb425bb99952e681d2f3d15))

### Breaking Changes

- **config**: `[source_lint]` and `require_examples` are removed. `packs validate` always requires
  valid and invalid examples for every exported check; list untested checks in `private` instead.


## v0.40.0 (2026-12-18)

### Features

- **hook**: Remove the hook severity keys and keep --min-severity
  ([#547](https://github.com/justmatias/rulepack/pull/547),
  [`bc16ea6`](https://github.com/justmatias/rulepack/commit/bc16ea6224c0ab1abbd4d3727ddfdad1718b148f))

### Breaking Changes

- **hook**: [hooks].post_edit_severity and [hooks].stop_severity are no longer accepted. Pass
  --min-severity on the hook command instead.


## v0.39.0 (2026-12-18)

### Features

- **lint**: Detect the changed-scan base from origin/HEAD
  ([#549](https://github.com/justmatias/rulepack/pull/549),
  [`4c6dfd2`](https://github.com/justmatias/rulepack/commit/4c6dfd29dc187f8ae2ba0c8a36b50492022d6215))


## v0.38.0 (2026-12-18)

### Bug Fixes

- **hooks**: Drop [hooks].enabled ([#550](https://github.com/justmatias/rulepack/pull/550),
  [`61e81fc`](https://github.com/justmatias/rulepack/commit/61e81fc30c9727f2295c63e95b602f7ee71d0476))

### Chores

- **packs**: Upgrade rule sources ([#548](https://github.com/justmatias/rulepack/pull/548),
  [`b7bed9a`](https://github.com/justmatias/rulepack/commit/b7bed9a7ad39cab625af3c55eb1773365144413d))

- **packs**: Upgrade rule sources ([#550](https://github.com/justmatias/rulepack/pull/550),
  [`61e81fc`](https://github.com/justmatias/rulepack/commit/61e81fc30c9727f2295c63e95b602f7ee71d0476))

- **packs**: Upgrade rule sources ([#546](https://github.com/justmatias/rulepack/pull/546),
  [`85e3601`](https://github.com/justmatias/rulepack/commit/85e3601748fa88c1bd208d85916342c5b470317c))

### Continuous Integration

- **latency**: Say when no fresh measurement has candidates
  ([#522](https://github.com/justmatias/rulepack/pull/522),
  [`e68f40b`](https://github.com/justmatias/rulepack/commit/e68f40b74a18898aa968bed25c6bab095995ab4d))

- **latency**: Show missing measurements instead of a clean verdict
  ([#522](https://github.com/justmatias/rulepack/pull/522),
  [`e68f40b`](https://github.com/justmatias/rulepack/commit/e68f40b74a18898aa968bed25c6bab095995ab4d))

### Features

- **cli**: Drop duplicate version subcommand
  ([#548](https://github.com/justmatias/rulepack/pull/548),
  [`b7bed9a`](https://github.com/justmatias/rulepack/commit/b7bed9a7ad39cab625af3c55eb1773365144413d))

- **config**: Always read local checks from lint/
  ([#546](https://github.com/justmatias/rulepack/pull/546),
  [`85e3601`](https://github.com/justmatias/rulepack/commit/85e3601748fa88c1bd208d85916342c5b470317c))

### Refactoring

- **cli**: Import commands statically so Import Linter sees them
  ([#528](https://github.com/justmatias/rulepack/pull/528),
  [`707073d`](https://github.com/justmatias/rulepack/commit/707073d154f0dff415be595ce0d654769e005133))

- **config**: Drop the checks_dir migration guard
  ([#546](https://github.com/justmatias/rulepack/pull/546),
  [`85e3601`](https://github.com/justmatias/rulepack/commit/85e3601748fa88c1bd208d85916342c5b470317c))

### Testing

- **latency**: Drop the reporter tests for now
  ([#522](https://github.com/justmatias/rulepack/pull/522),
  [`e68f40b`](https://github.com/justmatias/rulepack/commit/e68f40b74a18898aa968bed25c6bab095995ab4d))

- **lint**: Flag dynamic imports that Import Linter cannot see
  ([#528](https://github.com/justmatias/rulepack/pull/528),
  [`707073d`](https://github.com/justmatias/rulepack/commit/707073d154f0dff415be595ce0d654769e005133))


## v0.37.2 (2026-12-17)

### Bug Fixes

- **deps**: Require ast-grep-cli>=0.51.1 for SARIF 2.1.0 support
  ([#521](https://github.com/justmatias/rulepack/pull/521),
  [`e84995b`](https://github.com/justmatias/rulepack/commit/e84995b65ff060b482927ce9e20a6c366534ff5b))

### Build System

- Adopt mise for tool versions and contributor tasks
  ([#518](https://github.com/justmatias/rulepack/pull/518),
  [`fa2a237`](https://github.com/justmatias/rulepack/commit/fa2a237d7f03abe30854fc7d280302635e9cf645))

### Continuous Integration

- Run zizmor online audits on main and weekly schedule
  ([#519](https://github.com/justmatias/rulepack/pull/519),
  [`3ded279`](https://github.com/justmatias/rulepack/commit/3ded279a4ba8fbd6570113ad43cbf7a0c0d04f8b))

- Upload zizmor SARIF even when findings fail the job
  ([#520](https://github.com/justmatias/rulepack/pull/520),
  [`bfa25d6`](https://github.com/justmatias/rulepack/commit/bfa25d6c1fc6f69db71ab8da676f9c282e5da2ad))


## v0.37.1 (2026-12-17)

### Bug Fixes

- **bench**: Pass --min-severity warning in hook latency benchmark
  ([#510](https://github.com/justmatias/rulepack/pull/510),
  [`19cd970`](https://github.com/justmatias/rulepack/commit/19cd970d51cc4a55bde33a526cdff61d4e2fc6ba))

- **bench**: Restore warning workload in hook latency benchmark (#429)
  ([#510](https://github.com/justmatias/rulepack/pull/510),
  [`19cd970`](https://github.com/justmatias/rulepack/commit/19cd970d51cc4a55bde33a526cdff61d4e2fc6ba))

### Chores

- **config**: Autoupdate pre-commit hooks ([#514](https://github.com/justmatias/rulepack/pull/514),
  [`f54f241`](https://github.com/justmatias/rulepack/commit/f54f24149070a3706c6612b1da4d4b00040c0468))

- **deps**: Bump astral-sh/setup-uv from 7.6.0 to 10.4.2
  ([#517](https://github.com/justmatias/rulepack/pull/517),
  [`23b9396`](https://github.com/justmatias/rulepack/commit/23b9396bfd5408dd2a1d4a341f421bb5d26c11eb))

### Continuous Integration

- Block insecure GitHub Actions workflows with zizmor
  ([#516](https://github.com/justmatias/rulepack/pull/516),
  [`051376f`](https://github.com/justmatias/rulepack/commit/051376f505965d79f454517440ca25725054c4d7))

- Harden workflows against supply-chain attacks
  ([#516](https://github.com/justmatias/rulepack/pull/516),
  [`051376f`](https://github.com/justmatias/rulepack/commit/051376f505965d79f454517440ca25725054c4d7))

- **pre-commit**: Audit workflows with zizmor
  ([#516](https://github.com/justmatias/rulepack/pull/516),
  [`051376f`](https://github.com/justmatias/rulepack/commit/051376f505965d79f454517440ca25725054c4d7))

### Refactoring

- **bench**: Flatten omission-line check in read_result
  ([#510](https://github.com/justmatias/rulepack/pull/510),
  [`19cd970`](https://github.com/justmatias/rulepack/commit/19cd970d51cc4a55bde33a526cdff61d4e2fc6ba))

- **lint**: Drop staged and extensions from list_changed_files
  ([#507](https://github.com/justmatias/rulepack/pull/507),
  [`5a62de0`](https://github.com/justmatias/rulepack/commit/5a62de0c42279719c8ec649ef993ddfbb1560aa9))

- **lint**: Split lint into selection and scan subpackages
  ([#507](https://github.com/justmatias/rulepack/pull/507),
  [`5a62de0`](https://github.com/justmatias/rulepack/commit/5a62de0c42279719c8ec649ef993ddfbb1560aa9))

- **packs**: Separate catalog building from source resolution
  ([#514](https://github.com/justmatias/rulepack/pull/514),
  [`f54f241`](https://github.com/justmatias/rulepack/commit/f54f24149070a3706c6612b1da4d4b00040c0468))

- **utils**: Move write_to_stream out of the lint steps module
  ([#507](https://github.com/justmatias/rulepack/pull/507),
  [`5a62de0`](https://github.com/justmatias/rulepack/commit/5a62de0c42279719c8ec649ef993ddfbb1560aa9))


## v0.37.0 (2026-12-17)

### Bug Fixes

- **cli**: Name command registry test with a when clause
  ([#508](https://github.com/justmatias/rulepack/pull/508),
  [`98ebc5f`](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0))

- **lint**: Satisfy pylint in scan step and rename inspection tests
  ([#505](https://github.com/justmatias/rulepack/pull/505),
  [`181d997`](https://github.com/justmatias/rulepack/commit/181d9972810eca4c4f8e48bbd39b1a44285c9507))

### Chores

- Drop redundant EditorConfig file ([#502](https://github.com/justmatias/rulepack/pull/502),
  [`94033a0`](https://github.com/justmatias/rulepack/commit/94033a0c6e280d2cd2470ee6fe5222566bb6e2cc))

### Code Style

- **init**: Ruff-format InitPlan return in init.py
  ([#505](https://github.com/justmatias/rulepack/pull/505),
  [`181d997`](https://github.com/justmatias/rulepack/commit/181d9972810eca4c4f8e48bbd39b1a44285c9507))

### Features

- **cli**: Move pack validation out of consumer workflows
  ([#503](https://github.com/justmatias/rulepack/pull/503),
  [`dbc0bc7`](https://github.com/justmatias/rulepack/commit/dbc0bc72296aec50218397a54eb78ee2ee05441b))

- **init**: Limit initialization to Rulepack scaffolding
  ([#501](https://github.com/justmatias/rulepack/pull/501),
  [`03a0856`](https://github.com/justmatias/rulepack/commit/03a0856528a82962f12bed8b1b6d4bd7c50c40f8))

### Refactoring

- **cli**: Move commands into a commands subpackage
  ([#506](https://github.com/justmatias/rulepack/pull/506),
  [`d525035`](https://github.com/justmatias/rulepack/commit/d5250354c465adebd448d79dd4e19ebfabef1847))

- **cli**: Stop commands importing the dispatcher
  ([#506](https://github.com/justmatias/rulepack/pull/506),
  [`d525035`](https://github.com/justmatias/rulepack/commit/d5250354c465adebd448d79dd4e19ebfabef1847))

- **config**: Move personal rule discovery into config
  ([#508](https://github.com/justmatias/rulepack/pull/508),
  [`98ebc5f`](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0))

- **engine**: Hide subprocess output and parse inspection in engine
  ([#505](https://github.com/justmatias/rulepack/pull/505),
  [`181d997`](https://github.com/justmatias/rulepack/commit/181d9972810eca4c4f8e48bbd39b1a44285c9507))

- **init**: Merge init package into a single module
  ([#504](https://github.com/justmatias/rulepack/pull/504),
  [`6ecd86c`](https://github.com/justmatias/rulepack/commit/6ecd86cddc831797e8c79cfb6b0407296342788f))

- **rules**: Keep pack overrides on the rule selection
  ([#508](https://github.com/justmatias/rulepack/pull/508),
  [`98ebc5f`](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0))

- **rules**: Narrow the rules package to combining checks
  ([#508](https://github.com/justmatias/rulepack/pull/508),
  [`98ebc5f`](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0))

- **rules**: Open the lint sgconfig in one function
  ([#508](https://github.com/justmatias/rulepack/pull/508),
  [`98ebc5f`](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0))

- **sgconfig**: Read a config's rule folders through Sgconfig
  ([#508](https://github.com/justmatias/rulepack/pull/508),
  [`98ebc5f`](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0))

- **verify**: Move pack rule test reading out of rules
  ([#508](https://github.com/justmatias/rulepack/pull/508),
  [`98ebc5f`](https://github.com/justmatias/rulepack/commit/98ebc5fba814b56d5d4b456979e20741640523e0))

### Testing

- **init**: Simplify the empty configuration assertion
  ([#501](https://github.com/justmatias/rulepack/pull/501),
  [`03a0856`](https://github.com/justmatias/rulepack/commit/03a0856528a82962f12bed8b1b6d4bd7c50c40f8))


## v0.36.2 (2026-12-17)

### Bug Fixes

- **hook**: Deliver Cursor findings in the hook response
  ([#480](https://github.com/justmatias/rulepack/pull/480),
  [`26008a6`](https://github.com/justmatias/rulepack/commit/26008a6da0628f33854c6ece21e5a2d31dc23af4))

- **hook**: Leave Cursor afterFileEdit findings to stop
  ([#480](https://github.com/justmatias/rulepack/pull/480),
  [`26008a6`](https://github.com/justmatias/rulepack/commit/26008a6da0628f33854c6ece21e5a2d31dc23af4))

### Build System

- Bound sgconfig imports to config and utils
  ([#492](https://github.com/justmatias/rulepack/pull/492),
  [`cb13ba6`](https://github.com/justmatias/rulepack/commit/cb13ba6b63e622b9813c2b9cdbb72fa2218fe0fc))

### Chores

- **packs**: Upgrade rule sources ([#485](https://github.com/justmatias/rulepack/pull/485),
  [`489da82`](https://github.com/justmatias/rulepack/commit/489da82a66db370e18462ac563e4ed6cf2962c5c))

- **typing**: Use typing.Self for upgraded rulepack lint
  ([#485](https://github.com/justmatias/rulepack/pull/485),
  [`489da82`](https://github.com/justmatias/rulepack/commit/489da82a66db370e18462ac563e4ed6cf2962c5c))

### Documentation

- **hook**: State that Cursor scan warnings stay on stderr
  ([#480](https://github.com/justmatias/rulepack/pull/480),
  [`26008a6`](https://github.com/justmatias/rulepack/commit/26008a6da0628f33854c6ece21e5a2d31dc23af4))

### Refactoring

- Separate planning, rule discovery and scan execution
  ([#499](https://github.com/justmatias/rulepack/pull/499),
  [`e8fa231`](https://github.com/justmatias/rulepack/commit/e8fa231e8fe372d5f48c35f4be7d44607692b59d))

- **config**: Move config description out of cli
  ([#485](https://github.com/justmatias/rulepack/pull/485),
  [`489da82`](https://github.com/justmatias/rulepack/commit/489da82a66db370e18462ac563e4ed6cf2962c5c))

- **engine**: Centralize ast-grep command construction
  ([#490](https://github.com/justmatias/rulepack/pull/490),
  [`f8c9635`](https://github.com/justmatias/rulepack/commit/f8c963544a884a57e0e96035dcb07f08a2a7cf64))

- **hook**: Make the scan worker safe to import
  ([#499](https://github.com/justmatias/rulepack/pull/499),
  [`e8fa231`](https://github.com/justmatias/rulepack/commit/e8fa231e8fe372d5f48c35f4be7d44607692b59d))

- **hook**: Move lint scan worker out of cli
  ([#493](https://github.com/justmatias/rulepack/pull/493),
  [`23470f9`](https://github.com/justmatias/rulepack/commit/23470f911ddad2908ef546052578b95e603a3586))

- **hook**: Select every harness through one parse seam
  ([#491](https://github.com/justmatias/rulepack/pull/491),
  [`4647047`](https://github.com/justmatias/rulepack/commit/464704731e227574037c7c393a1df10fb38f8eee))

- **init**: Isolate pre-commit and Poe file planning
  ([#499](https://github.com/justmatias/rulepack/pull/499),
  [`e8fa231`](https://github.com/justmatias/rulepack/commit/e8fa231e8fe372d5f48c35f4be7d44607692b59d))

- **lint**: Separate scans and SARIF handling from shared steps
  ([#499](https://github.com/justmatias/rulepack/pull/499),
  [`e8fa231`](https://github.com/justmatias/rulepack/commit/e8fa231e8fe372d5f48c35f4be7d44607692b59d))

- **packs**: Separate lock planning from pack operations
  ([#499](https://github.com/justmatias/rulepack/pull/499),
  [`e8fa231`](https://github.com/justmatias/rulepack/commit/e8fa231e8fe372d5f48c35f4be7d44607692b59d))

- **rules**: Share pack case discovery outside config generation
  ([#499](https://github.com/justmatias/rulepack/pull/499),
  [`e8fa231`](https://github.com/justmatias/rulepack/commit/e8fa231e8fe372d5f48c35f4be7d44607692b59d))


## v0.36.1 (2026-12-16)

### Bug Fixes

- **test**: Reject an empty step selection ([#484](https://github.com/justmatias/rulepack/pull/484),
  [`a6157ae`](https://github.com/justmatias/rulepack/commit/a6157ae56b8dd2292c0c2374d5871c91f8387173))


## v0.36.0 (2026-12-16)

### Features

- **hooks**: Support Antigravity lifecycle hooks
  ([#476](https://github.com/justmatias/rulepack/pull/476),
  [`0447ca7`](https://github.com/justmatias/rulepack/commit/0447ca771b7f1b46e9869fb1f74b5c47cc3fc858))

### Refactoring

- **hook**: Isolate harness input and session reporting
  ([#463](https://github.com/justmatias/rulepack/pull/463),
  [`d190ce5`](https://github.com/justmatias/rulepack/commit/d190ce546bb6b76617709d0d1f484772727533e1))

- **hook**: Remove unverified Gemini CLI harness support
  ([#475](https://github.com/justmatias/rulepack/pull/475),
  [`952222d`](https://github.com/justmatias/rulepack/commit/952222de6a75306d9c7f39295275641781268d17))

- **hooks**: Let Antigravity parse its own payload
  ([#476](https://github.com/justmatias/rulepack/pull/476),
  [`0447ca7`](https://github.com/justmatias/rulepack/commit/0447ca771b7f1b46e9869fb1f74b5c47cc3fc858))

- **hooks**: Validate provider payloads with a tagged union
  ([#476](https://github.com/justmatias/rulepack/pull/476),
  [`0447ca7`](https://github.com/justmatias/rulepack/commit/0447ca771b7f1b46e9869fb1f74b5c47cc3fc858))

- **init**: Preview and apply the same init plan
  ([#478](https://github.com/justmatias/rulepack/pull/478),
  [`5c2254d`](https://github.com/justmatias/rulepack/commit/5c2254d098e5526c634d36070ffc2f815dac4832))

- **lint**: Own scan file selection in select_scan
  ([#477](https://github.com/justmatias/rulepack/pull/477),
  [`47e1249`](https://github.com/justmatias/rulepack/commit/47e124957dcf0a8f53c510f8eb53df6ae607e90e))

- **lint**: Own the SARIF report lifecycle in lint
  ([#481](https://github.com/justmatias/rulepack/pull/481),
  [`11dbb68`](https://github.com/justmatias/rulepack/commit/11dbb6889051b0aac8bd803a19d89cfba43f936c))

- **lint**: Own the SARIF report lifecycle in run_lint_scan
  ([#481](https://github.com/justmatias/rulepack/pull/481),
  [`11dbb68`](https://github.com/justmatias/rulepack/commit/11dbb6889051b0aac8bd803a19d89cfba43f936c))

- **packs**: Share lock planning across pack consumers
  ([#479](https://github.com/justmatias/rulepack/pull/479),
  [`ab2b396`](https://github.com/justmatias/rulepack/commit/ab2b3960059e20e976b78ba19af4b869d5d7bd38))

- **rules**: Annotate rule selection with Self
  ([#482](https://github.com/justmatias/rulepack/pull/482),
  [`4cf5b84`](https://github.com/justmatias/rulepack/commit/4cf5b84c59c21ba0a597c91a84bba172ab1b832d))

- **rules**: Make rule selection a RuleSelection factory
  ([#482](https://github.com/justmatias/rulepack/pull/482),
  [`4cf5b84`](https://github.com/justmatias/rulepack/commit/4cf5b84c59c21ba0a597c91a84bba172ab1b832d))

- **rules**: Select rules apart from the generated config
  ([#482](https://github.com/justmatias/rulepack/pull/482),
  [`4cf5b84`](https://github.com/justmatias/rulepack/commit/4cf5b84c59c21ba0a597c91a84bba172ab1b832d))

### Testing

- **cli**: Cover config --rules when ast-grep cannot start
  ([#462](https://github.com/justmatias/rulepack/pull/462),
  [`38507c3`](https://github.com/justmatias/rulepack/commit/38507c35113f90a24e3d6f3dd6bcac0231c405fa))

- **cli**: Replace an old SARIF report after clean and failing scans
  ([#481](https://github.com/justmatias/rulepack/pull/481),
  [`11dbb68`](https://github.com/justmatias/rulepack/commit/11dbb6889051b0aac8bd803a19d89cfba43f936c))

- **init**: Compare the confirmed run's preview with its effects
  ([#478](https://github.com/justmatias/rulepack/pull/478),
  [`5c2254d`](https://github.com/justmatias/rulepack/commit/5c2254d098e5526c634d36070ffc2f815dac4832))

- **lint**: Cover the SARIF report when lint runs without the CLI
  ([#481](https://github.com/justmatias/rulepack/pull/481),
  [`11dbb68`](https://github.com/justmatias/rulepack/commit/11dbb6889051b0aac8bd803a19d89cfba43f936c))

- **verify**: Cover step ordering, continuation and unknown steps
  ([#483](https://github.com/justmatias/rulepack/pull/483),
  [`de41e22`](https://github.com/justmatias/rulepack/commit/de41e22221ae5a6d5593c5ea77965a6f98806bcc))


## v0.35.0 (2026-12-16)

### Bug Fixes

- **hook**: Retain complete diagnostic groups across reports
  ([#351](https://github.com/justmatias/rulepack/pull/351),
  [`10162a7`](https://github.com/justmatias/rulepack/commit/10162a7f10420fc1a6b5d816f754e5a7306601ad))

- **lint**: Reject non-array findings instead of splitting them
  ([#461](https://github.com/justmatias/rulepack/pull/461),
  [`3dba515`](https://github.com/justmatias/rulepack/commit/3dba5150295fe6dc0337aab73c6481787d316075))

### Chores

- **config**: Autoupdate pre-commit hooks ([#351](https://github.com/justmatias/rulepack/pull/351),
  [`10162a7`](https://github.com/justmatias/rulepack/commit/10162a7f10420fc1a6b5d816f754e5a7306601ad))

- **config**: Autoupdate pre-commit hooks ([#454](https://github.com/justmatias/rulepack/pull/454),
  [`5752e4d`](https://github.com/justmatias/rulepack/commit/5752e4d5eebb4b95abde8e45046cb5ceb7f06d5a))

- **lint**: Resolve Polyfactory types in the mypy hook
  ([#454](https://github.com/justmatias/rulepack/pull/454),
  [`5752e4d`](https://github.com/justmatias/rulepack/commit/5752e4d5eebb4b95abde8e45046cb5ceb7f06d5a))

- **packs**: Upgrade rule sources ([#351](https://github.com/justmatias/rulepack/pull/351),
  [`10162a7`](https://github.com/justmatias/rulepack/commit/10162a7f10420fc1a6b5d816f754e5a7306601ad))

- **packs**: Upgrade rule sources ([#456](https://github.com/justmatias/rulepack/pull/456),
  [`4c196e3`](https://github.com/justmatias/rulepack/commit/4c196e3d07fbd0604b5edf45354f28fdba62eaf4))

### Continuous Integration

- Check dependencies and enable Ruff complexity and Refurb rules
  ([#456](https://github.com/justmatias/rulepack/pull/456),
  [`4c196e3`](https://github.com/justmatias/rulepack/commit/4c196e3d07fbd0604b5edf45354f28fdba62eaf4))

### Documentation

- **hooks**: Add deduplication example and history limits
  ([#459](https://github.com/justmatias/rulepack/pull/459),
  [`4b8a767`](https://github.com/justmatias/rulepack/commit/4b8a7677e3aaf5b76a849fb324e5f14b01a46bc3))

- **hooks**: Align reference.md with per-finding session deduplication
  ([#459](https://github.com/justmatias/rulepack/pull/459),
  [`4b8a767`](https://github.com/justmatias/rulepack/commit/4b8a7677e3aaf5b76a849fb324e5f14b01a46bc3))

- **hooks**: Explain per-finding deduplication with an example
  ([#459](https://github.com/justmatias/rulepack/pull/459),
  [`4b8a767`](https://github.com/justmatias/rulepack/commit/4b8a7677e3aaf5b76a849fb324e5f14b01a46bc3))

### Features

- **hook**: Group agent diagnostics and bound hook output
  ([#351](https://github.com/justmatias/rulepack/pull/351),
  [`10162a7`](https://github.com/justmatias/rulepack/commit/10162a7f10420fc1a6b5d816f754e5a7306601ad))

- **hook**: Group diagnostics and isolate harness delivery
  ([#351](https://github.com/justmatias/rulepack/pull/351),
  [`10162a7`](https://github.com/justmatias/rulepack/commit/10162a7f10420fc1a6b5d816f754e5a7306601ad))

### Refactoring

- **packs**: Carry the update scope in the planned lock
  ([#460](https://github.com/justmatias/rulepack/pull/460),
  [`f2ded71`](https://github.com/justmatias/rulepack/commit/f2ded712ffb030f46d17dfffba3aa852d0eb46b0))

- **packs**: Centralize named source selection for update and dry-run
  ([#460](https://github.com/justmatias/rulepack/pull/460),
  [`f2ded71`](https://github.com/justmatias/rulepack/commit/f2ded712ffb030f46d17dfffba3aa852d0eb46b0))

- **packs**: Centralize source selection for update and dry-run
  ([#460](https://github.com/justmatias/rulepack/pull/460),
  [`f2ded71`](https://github.com/justmatias/rulepack/commit/f2ded712ffb030f46d17dfffba3aa852d0eb46b0))


## v0.34.4 (2026-12-16)

### Bug Fixes

- **cli**: Handle tool launch failures consistently across commands
  ([#450](https://github.com/justmatias/rulepack/pull/450),
  [`7e6d851`](https://github.com/justmatias/rulepack/commit/7e6d8514ca963b1fe36f35fd17052cb4a3c3387e))

- **hook**: Report the right occurrence across edits and stops
  ([#452](https://github.com/justmatias/rulepack/pull/452),
  [`a6ea560`](https://github.com/justmatias/rulepack/commit/a6ea560eaf79cb76e4ab436d6a44bc96b1474f14))

- **packs**: Align rule test path boundary with source root
  ([#449](https://github.com/justmatias/rulepack/pull/449),
  [`51fe1c7`](https://github.com/justmatias/rulepack/commit/51fe1c7b51194b327a2f3624fd915db4e5416b25))

### Chores

- **deps**: Bump ast-grep-cli from 0.51.3 to 0.51.4
  ([#453](https://github.com/justmatias/rulepack/pull/453),
  [`2b0fa6a`](https://github.com/justmatias/rulepack/commit/2b0fa6ac7decdd4ca18f5455e3286f582463a8c9))

- **packs**: Upgrade rule sources ([#449](https://github.com/justmatias/rulepack/pull/449),
  [`51fe1c7`](https://github.com/justmatias/rulepack/commit/51fe1c7b51194b327a2f3624fd915db4e5416b25))

- **packs**: Upgrade rule sources ([#453](https://github.com/justmatias/rulepack/pull/453),
  [`2b0fa6a`](https://github.com/justmatias/rulepack/commit/2b0fa6ac7decdd4ca18f5455e3286f582463a8c9))

- **packs**: Upgrade rule sources ([#448](https://github.com/justmatias/rulepack/pull/448),
  [`4a0193b`](https://github.com/justmatias/rulepack/commit/4a0193be574d187ee36081625626c37dbe1112fe))

- **packs**: Upgrade rule sources ([#451](https://github.com/justmatias/rulepack/pull/451),
  [`9e4ad89`](https://github.com/justmatias/rulepack/commit/9e4ad8973d2d408f8eeec8b2dd68d8f63207a7f6))

- **packs**: Upgrade rule sources ([#450](https://github.com/justmatias/rulepack/pull/450),
  [`7e6d851`](https://github.com/justmatias/rulepack/commit/7e6d8514ca963b1fe36f35fd17052cb4a3c3387e))

- **packs**: Upgrade rule sources ([#443](https://github.com/justmatias/rulepack/pull/443),
  [`ea4ef51`](https://github.com/justmatias/rulepack/commit/ea4ef51c6051eb5a13e3e091226f17102da9b069))

### Refactoring

- **architecture**: Guard reverse imports from lint and packs
  ([#448](https://github.com/justmatias/rulepack/pull/448),
  [`4a0193b`](https://github.com/justmatias/rulepack/commit/4a0193be574d187ee36081625626c37dbe1112fe))

- **hooks**: Derive severity ranks from the configured choices
  ([#451](https://github.com/justmatias/rulepack/pull/451),
  [`9e4ad89`](https://github.com/justmatias/rulepack/commit/9e4ad8973d2d408f8eeec8b2dd68d8f63207a7f6))

- **init**: Take the interactive checks dir default from config
  ([#443](https://github.com/justmatias/rulepack/pull/443),
  [`ea4ef51`](https://github.com/justmatias/rulepack/commit/ea4ef51c6051eb5a13e3e091226f17102da9b069))


## v0.34.3 (2026-12-16)

### Bug Fixes

- **cli**: Align version command argv with dispatcher
  ([#427](https://github.com/justmatias/rulepack/pull/427),
  [`7425e0b`](https://github.com/justmatias/rulepack/commit/7425e0b370aad49146b2e7ff7b192cbe52ac1557))

- **test**: Scope coverage gate to rulepack
  ([#427](https://github.com/justmatias/rulepack/pull/427),
  [`7425e0b`](https://github.com/justmatias/rulepack/commit/7425e0b370aad49146b2e7ff7b192cbe52ac1557))

### Chores

- **comments**: Remove redundant code comments
  ([#427](https://github.com/justmatias/rulepack/pull/427),
  [`7425e0b`](https://github.com/justmatias/rulepack/commit/7425e0b370aad49146b2e7ff7b192cbe52ac1557))

- **comments**: Remove redundant comments ([#427](https://github.com/justmatias/rulepack/pull/427),
  [`7425e0b`](https://github.com/justmatias/rulepack/commit/7425e0b370aad49146b2e7ff7b192cbe52ac1557))

- **coverage**: Include tests in coverage reports
  ([#427](https://github.com/justmatias/rulepack/pull/427),
  [`7425e0b`](https://github.com/justmatias/rulepack/commit/7425e0b370aad49146b2e7ff7b192cbe52ac1557))

### Code Style

- **test**: Format keyword-only CLI calls ([#427](https://github.com/justmatias/rulepack/pull/427),
  [`7425e0b`](https://github.com/justmatias/rulepack/commit/7425e0b370aad49146b2e7ff7b192cbe52ac1557))


## v0.34.2 (2026-12-16)

### Bug Fixes

- **lint**: Refuse SARIF destinations that collide with lint inputs
  ([#428](https://github.com/justmatias/rulepack/pull/428),
  [`12ff7f8`](https://github.com/justmatias/rulepack/commit/12ff7f82a49be2b3dac6f31cc8cdf5136ac57dae))

### Testing

- Prune stale tests and build test models with polyfactory
  ([#426](https://github.com/justmatias/rulepack/pull/426),
  [`32ea504`](https://github.com/justmatias/rulepack/commit/32ea5048ab1a84b0aacc8bd546c0f996fe782399))


## v0.34.1 (2026-12-16)

### Bug Fixes

- **cli**: Reject --staged combined with --base-ref in lint
  ([#423](https://github.com/justmatias/rulepack/pull/423),
  [`c13809f`](https://github.com/justmatias/rulepack/commit/c13809f3f228e44e8ffecc3390b194b1a962ed25))

- **hooks**: Preserve completed findings when a later scan fails
  ([#424](https://github.com/justmatias/rulepack/pull/424),
  [`85aae49`](https://github.com/justmatias/rulepack/commit/85aae49faca33273fcfacda21d296759b1302893))

### Chores

- **lint**: Enable Pylint checks that no longer need suppressing
  ([#425](https://github.com/justmatias/rulepack/pull/425),
  [`c5fbe4f`](https://github.com/justmatias/rulepack/commit/c5fbe4f75c0b5064cd95ee4145a960733fa214f3))


## v0.34.0 (2026-12-16)

### Bug Fixes

- **hook**: Normalize backslashes in relative file keys on POSIX
  ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))

### Chores

- **packs**: Upgrade rule sources ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))

### Features

- **hook**: Deduplicate individual findings across edits and stops
  ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))

### Refactoring

- **hook**: Address diff-review and lean-review findings
  ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))

- **hook**: Simplify session state reconciliation
  ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))

### Testing

- **hook**: Extract setup fixtures and use polyfactory
  ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))

- **hook**: Infer FindingFactory model and extract finding fixtures
  ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))

- **hook**: Pass warning severity to post-edit deduplication tests
  ([#420](https://github.com/justmatias/rulepack/pull/420),
  [`1b12a68`](https://github.com/justmatias/rulepack/commit/1b12a68d67eeeff27c39337a4d8ff3ed1c3a50be))


## v0.33.1 (2026-12-16)

### Bug Fixes

- **cli**: Report operational failures consistently without tracebacks
  ([#422](https://github.com/justmatias/rulepack/pull/422),
  [`3aa2f84`](https://github.com/justmatias/rulepack/commit/3aa2f848bd76019e10a9263f7a73e4c70999b420))

### Chores

- **packs**: Upgrade rule sources ([#422](https://github.com/justmatias/rulepack/pull/422),
  [`3aa2f84`](https://github.com/justmatias/rulepack/commit/3aa2f848bd76019e10a9263f7a73e4c70999b420))

### Refactoring

- **cli**: Extract HOOK_ERRORS constant and simplify tests
  ([#422](https://github.com/justmatias/rulepack/pull/422),
  [`3aa2f84`](https://github.com/justmatias/rulepack/commit/3aa2f848bd76019e10a9263f7a73e4c70999b420))

### Testing

- Isolate tool lookup and terminal encoding in fixtures
  ([#421](https://github.com/justmatias/rulepack/pull/421),
  [`ce4f7b3`](https://github.com/justmatias/rulepack/commit/ce4f7b326a6f520a0268841d6232fc9541e73567))

- **cli**: Make SARIF write failure test deterministic on POSIX
  ([#422](https://github.com/justmatias/rulepack/pull/422),
  [`3aa2f84`](https://github.com/justmatias/rulepack/commit/3aa2f848bd76019e10a9263f7a73e4c70999b420))


## v0.33.0 (2026-12-15)

### Documentation

- Map Rulepack architecture for contributors
  ([#418](https://github.com/justmatias/rulepack/pull/418),
  [`1c7ce77`](https://github.com/justmatias/rulepack/commit/1c7ce773435e21dbd19c5ebaeaed6804c2db9f51))

### Features

- **hooks**: Filter agent feedback by severity and hook event
  ([#360](https://github.com/justmatias/rulepack/pull/360),
  [`52ba266`](https://github.com/justmatias/rulepack/commit/52ba266dc32d1e2a41cbb36dfa253c0fbba4983b))

### Refactoring

- **hooks**: Derive severity choices and reuse post-edit fixture
  ([#360](https://github.com/justmatias/rulepack/pull/360),
  [`52ba266`](https://github.com/justmatias/rulepack/commit/52ba266dc32d1e2a41cbb36dfa253c0fbba4983b))

- **verify**: Keep scan-only options out of verification
  ([#419](https://github.com/justmatias/rulepack/pull/419),
  [`fd2b745`](https://github.com/justmatias/rulepack/commit/fd2b745a934fdce75db9eac6c07e814798acd8aa))


## v0.32.2 (2026-12-15)

### Bug Fixes

- **website**: Override css-what to ^8.1.0 for GHSA-9j36-46c5-8qff
  ([#415](https://github.com/justmatias/rulepack/pull/415),
  [`f6ae6cf`](https://github.com/justmatias/rulepack/commit/f6ae6cf148ea82fd534b578b4f8a9164b45cf936))

### Refactoring

- **cli**: Extract dispatcher and standardize initializer
  ([#414](https://github.com/justmatias/rulepack/pull/414),
  [`9f5061e`](https://github.com/justmatias/rulepack/commit/9f5061e824fc88c1ccb5d4a2ffc2b095fb469646))


## v0.32.1 (2026-12-15)

### Build System

- Validate package metadata and use PEP 639 license
  ([#402](https://github.com/justmatias/rulepack/pull/402),
  [`c6c7a61`](https://github.com/justmatias/rulepack/commit/c6c7a61cc324bc73e1954f7c31d6d93c63a6dd44))

### Chores

- **config**: Autoupdate pre-commit hooks ([#363](https://github.com/justmatias/rulepack/pull/363),
  [`15d2a94`](https://github.com/justmatias/rulepack/commit/15d2a94b47b3970c6c82816bab7f73bfc70e2e44))

- **config**: Autoupdate pre-commit hooks ([#356](https://github.com/justmatias/rulepack/pull/356),
  [`93e48d4`](https://github.com/justmatias/rulepack/commit/93e48d42fc8078b8363389b5eb5e6de527d22e36))

- **config**: Autoupdate pre-commit hooks ([#357](https://github.com/justmatias/rulepack/pull/357),
  [`7ab2779`](https://github.com/justmatias/rulepack/commit/7ab277937807f72151a3c1af99e64501cd8cb853))

- **deps**: Bump actions/setup-node from 6 to 7
  ([#355](https://github.com/justmatias/rulepack/pull/355),
  [`3993e2b`](https://github.com/justmatias/rulepack/commit/3993e2bdd05175762b4e4c7b0a1e44fda58bef6c))

- **deps-dev**: Bump hypothesis from 6.170.40 to 6.173.2
  ([#356](https://github.com/justmatias/rulepack/pull/356),
  [`93e48d4`](https://github.com/justmatias/rulepack/commit/93e48d42fc8078b8363389b5eb5e6de527d22e36))

- **deps-dev**: Bump pytest-xdist from 3.8.0 to 3.9.0
  ([#358](https://github.com/justmatias/rulepack/pull/358),
  [`fecfbf3`](https://github.com/justmatias/rulepack/commit/fecfbf300e8e8f370a066503bbacefabbc691904))

- **deps-dev**: Bump types-pyyaml ([#357](https://github.com/justmatias/rulepack/pull/357),
  [`7ab2779`](https://github.com/justmatias/rulepack/commit/7ab277937807f72151a3c1af99e64501cd8cb853))

- **deps-dev**: Bump types-pyyaml to 6.0.12.20261206
  ([#357](https://github.com/justmatias/rulepack/pull/357),
  [`7ab2779`](https://github.com/justmatias/rulepack/commit/7ab277937807f72151a3c1af99e64501cd8cb853))

- **lint**: Expand Ruff rules for bugbear, perf, sim and pyupgrade
  ([#410](https://github.com/justmatias/rulepack/pull/410),
  [`7013611`](https://github.com/justmatias/rulepack/commit/7013611a2603d8078d7cdd5914202155f8de8ebb))

- **mypy**: Enable stricter checks and parameterize bare generics
  ([#411](https://github.com/justmatias/rulepack/pull/411),
  [`d2857dd`](https://github.com/justmatias/rulepack/commit/d2857dd22dbe970d733baa76e760abbecaedab6f))

### Documentation

- Add a rulepack website with searchable guides and Vercel builds
  ([#354](https://github.com/justmatias/rulepack/pull/354),
  [`f664e05`](https://github.com/justmatias/rulepack/commit/f664e05d44bd03d8246a6ac570d22586707b7dc7))

- Decouple guides from migration history ([#353](https://github.com/justmatias/rulepack/pull/353),
  [`1b1e2f9`](https://github.com/justmatias/rulepack/commit/1b1e2f976c4d374c5670765b83a760df6b565055))

- Move rulepack guides and package links to Vercel
  ([#359](https://github.com/justmatias/rulepack/pull/359),
  [`0bd1cf0`](https://github.com/justmatias/rulepack/commit/0bd1cf0810cd4d45051ea739fd8b6142a68161fb))

- Restructure README with quick start, example, and trust model
  ([#352](https://github.com/justmatias/rulepack/pull/352),
  [`d15a715`](https://github.com/justmatias/rulepack/commit/d15a7155e2ff0e2737c0581386fee1c1aba02450))

- **website**: Redesign home page, navbar, and footer
  ([#361](https://github.com/justmatias/rulepack/pull/361),
  [`97d7a36`](https://github.com/justmatias/rulepack/commit/97d7a36a35bf1ef704b7e85c6481037e880d7158))

- **website**: Tighten borders and switch to Geist fonts
  ([#361](https://github.com/justmatias/rulepack/pull/361),
  [`97d7a36`](https://github.com/justmatias/rulepack/commit/97d7a36a35bf1ef704b7e85c6481037e880d7158))

### Performance Improvements

- **packs**: Reuse git ref listings during pack upgrades
  ([#412](https://github.com/justmatias/rulepack/pull/412),
  [`794781f`](https://github.com/justmatias/rulepack/commit/794781f4ee6ebe204e519470845dfe680df2dee1))

### Refactoring

- Enforce package dependency direction and privacy contracts
  ([#375](https://github.com/justmatias/rulepack/pull/375),
  [`e3a86e4`](https://github.com/justmatias/rulepack/commit/e3a86e48a7d6376e224641da141eaaba8152b7fb))

- **cli**: Consolidate command handlers into rulepack.cli
  ([#367](https://github.com/justmatias/rulepack/pull/367),
  [`e70bc4f`](https://github.com/justmatias/rulepack/commit/e70bc4f7f926297e53d2f62e9dd296e9ec541667))

- **cli**: Extract init and packs operations from CLI
  ([#373](https://github.com/justmatias/rulepack/pull/373),
  [`b199a5f`](https://github.com/justmatias/rulepack/commit/b199a5fd9d01fafe9a5030e08361b4a45a44bf49))

- **cli**: Move argparse option helpers into rulepack.cli
  ([#371](https://github.com/justmatias/rulepack/pull/371),
  [`35a39bf`](https://github.com/justmatias/rulepack/commit/35a39bf3d0d2fdf9e0f6cb3fe5de61bee4853517))

- **hook**: Separate hook orchestration from CLI
  ([#365](https://github.com/justmatias/rulepack/pull/365),
  [`54fb2dc`](https://github.com/justmatias/rulepack/commit/54fb2dcdff0507433af3f0ec05606b5869cc593c))

- **lint**: Separate scan execution from CLI reporting
  ([#403](https://github.com/justmatias/rulepack/pull/403),
  [`ed8b8f5`](https://github.com/justmatias/rulepack/commit/ed8b8f518214d6e444986e1c692088673613a538))

- **lint**: Share project scan execution with init
  ([#363](https://github.com/justmatias/rulepack/pull/363),
  [`15d2a94`](https://github.com/justmatias/rulepack/commit/15d2a94b47b3970c6c82816bab7f73bfc70e2e44))

- **packs**: Share source locking between init and packs
  ([#362](https://github.com/justmatias/rulepack/pull/362),
  [`4006519`](https://github.com/justmatias/rulepack/commit/400651943a905f28c42b58de1544dcbef6697d7a))

- **rules**: Extract shared rule resolution into rulepack.rules
  ([#374](https://github.com/justmatias/rulepack/pull/374),
  [`dc0912f`](https://github.com/justmatias/rulepack/commit/dc0912fe8a76472eae7b6211f7446fc4ce876f98))

- **tests**: Simplify distinct-repository pin assertions
  ([#412](https://github.com/justmatias/rulepack/pull/412),
  [`794781f`](https://github.com/justmatias/rulepack/commit/794781f4ee6ebe204e519470845dfe680df2dee1))

- **verify**: Move verification orchestration into rulepack.verify
  ([#372](https://github.com/justmatias/rulepack/pull/372),
  [`cde4a1c`](https://github.com/justmatias/rulepack/commit/cde4a1cb8ef5b81d6fcb03c49bd2a626707ef5e3))

- **verify**: Separate check verification from lint
  ([#364](https://github.com/justmatias/rulepack/pull/364),
  [`f95c335`](https://github.com/justmatias/rulepack/commit/f95c33561153dcf442bf6cfedf2992b81f7c8637))

### Testing

- Decouple pack-selection assertions and clean up stale fixtures
  ([#404](https://github.com/justmatias/rulepack/pull/404),
  [`e5f5c7b`](https://github.com/justmatias/rulepack/commit/e5f5c7bf2cc1d8b58de24b0e942a4c0fd5a1ded9))

- Mirror command CLI and hook runner tests ([#393](https://github.com/justmatias/rulepack/pull/393),
  [`255abea`](https://github.com/justmatias/rulepack/commit/255abea7704dbb6caf11da1ea8e3374c65925697))

- Mirror verify and cli packages in tests ([#368](https://github.com/justmatias/rulepack/pull/368),
  [`60f6b34`](https://github.com/justmatias/rulepack/commit/60f6b342e4e1677e81a7257c7f7e9f07631fd5bc))

- **cli**: Detect drift between command registry and import contract
  ([#413](https://github.com/justmatias/rulepack/pull/413),
  [`cc43753`](https://github.com/justmatias/rulepack/commit/cc43753977ca99579b9a24270c283b223ebb1b51))

- **cli**: Scope command fixtures and split large test modules
  ([#405](https://github.com/justmatias/rulepack/pull/405),
  [`7984e8e`](https://github.com/justmatias/rulepack/commit/7984e8e18a61a3757212d7a3304b0cbb95b3bcfb))

- **wheel**: Cover version, config, test, and hook commands
  ([#408](https://github.com/justmatias/rulepack/pull/408),
  [`f5c227c`](https://github.com/justmatias/rulepack/commit/f5c227c5571f747c1ae7c99c7ac763c7beb83967))


## v0.32.0 (2026-12-14)

### Chores

- **packs**: Upgrade rule sources ([#350](https://github.com/justmatias/rulepack/pull/350),
  [`ea6fcfc`](https://github.com/justmatias/rulepack/commit/ea6fcfc357fb4c204cff3d85e47c8c3e41097771))

### Features

- **hooks**: Limit stop-hook continuations to one pass per turn
  ([#350](https://github.com/justmatias/rulepack/pull/350),
  [`ea6fcfc`](https://github.com/justmatias/rulepack/commit/ea6fcfc357fb4c204cff3d85e47c8c3e41097771))


## v0.31.20 (2026-12-14)

### Bug Fixes

- **packs**: Allow removal from mixed and inline pack lists
  ([#348](https://github.com/justmatias/rulepack/pull/348),
  [`a808abb`](https://github.com/justmatias/rulepack/commit/a808abb7487b337e4ad9df4bcc8ece9fec9f8201))

- **packs**: Capture git output in temp files to avoid pipe hangs
  ([#349](https://github.com/justmatias/rulepack/pull/349),
  [`663291a`](https://github.com/justmatias/rulepack/commit/663291ae40c54f107da4ea6a3358d13b63026863))

- **packs**: Normalize pack entries when removing selections
  ([#348](https://github.com/justmatias/rulepack/pull/348),
  [`a808abb`](https://github.com/justmatias/rulepack/commit/a808abb7487b337e4ad9df4bcc8ece9fec9f8201))

- **packs**: Time out network git calls during pack fetches
  ([#349](https://github.com/justmatias/rulepack/pull/349),
  [`663291a`](https://github.com/justmatias/rulepack/commit/663291ae40c54f107da4ea6a3358d13b63026863))

### Chores

- **packs**: Upgrade rule sources ([#349](https://github.com/justmatias/rulepack/pull/349),
  [`663291a`](https://github.com/justmatias/rulepack/commit/663291ae40c54f107da4ea6a3358d13b63026863))

### Testing

- **packs**: Verify mixed removals from a shared locked setup
  ([#348](https://github.com/justmatias/rulepack/pull/348),
  [`a808abb`](https://github.com/justmatias/rulepack/commit/a808abb7487b337e4ad9df4bcc8ece9fec9f8201))


## v0.31.19 (2026-12-14)

### Bug Fixes

- **packs**: Report invalid pack names when loading manifests
  ([#347](https://github.com/justmatias/rulepack/pull/347),
  [`c88069b`](https://github.com/justmatias/rulepack/commit/c88069b1e96e897b1693f99aa8a4710a32edb345))

- **packs**: Validate pack names when loading manifests
  ([#347](https://github.com/justmatias/rulepack/pull/347),
  [`c88069b`](https://github.com/justmatias/rulepack/commit/c88069b1e96e897b1693f99aa8a4710a32edb345))

### Chores

- **packs**: Upgrade rule sources ([#347](https://github.com/justmatias/rulepack/pull/347),
  [`c88069b`](https://github.com/justmatias/rulepack/commit/c88069b1e96e897b1693f99aa8a4710a32edb345))

### Documentation

- **hooks**: Clarify exit codes and repeated stop reports
  ([#327](https://github.com/justmatias/rulepack/pull/327),
  [`b6c3bdf`](https://github.com/justmatias/rulepack/commit/b6c3bdf40dce236d17b3bfd83ae07cf6766e433f))

- **hooks**: Clarify exit codes for scan errors and timeouts
  ([#327](https://github.com/justmatias/rulepack/pull/327),
  [`b6c3bdf`](https://github.com/justmatias/rulepack/commit/b6c3bdf40dce236d17b3bfd83ae07cf6766e433f))

- **hooks**: Explain when stop repeats a report
  ([#327](https://github.com/justmatias/rulepack/pull/327),
  [`b6c3bdf`](https://github.com/justmatias/rulepack/commit/b6c3bdf40dce236d17b3bfd83ae07cf6766e433f))

### Testing

- **packs**: Verify wildcard selection and traceback-free errors
  ([#347](https://github.com/justmatias/rulepack/pull/347),
  [`c88069b`](https://github.com/justmatias/rulepack/commit/c88069b1e96e897b1693f99aa8a4710a32edb345))


## v0.31.18 (2026-12-14)

### Bug Fixes

- **init**: Name a local input error before writing any file
  ([#319](https://github.com/justmatias/rulepack/pull/319),
  [`31feb05`](https://github.com/justmatias/rulepack/commit/31feb05689cd9fdeda6ec663d553f5208459dd10))

- **init**: Validate existing pack sources before writing files
  ([#319](https://github.com/justmatias/rulepack/pull/319),
  [`31feb05`](https://github.com/justmatias/rulepack/commit/31feb05689cd9fdeda6ec663d553f5208459dd10))


## v0.31.17 (2026-12-14)

### Bug Fixes

- **lint**: Keep pack checks when the local rule file is ignored
  ([#326](https://github.com/justmatias/rulepack/pull/326),
  [`02a6c7e`](https://github.com/justmatias/rulepack/commit/02a6c7ed941e4f535d3013b3a5409d7271ac6f5a))


## v0.31.16 (2026-12-13)

### Bug Fixes

- **lint**: Reject unknown overrides when no packs are selected
  ([#323](https://github.com/justmatias/rulepack/pull/323),
  [`af9c2c4`](https://github.com/justmatias/rulepack/commit/af9c2c4a32e155439b5c38af6a86df7f44a85738))

### Refactoring

- **packs**: Validate update packs once for preview and apply
  ([#325](https://github.com/justmatias/rulepack/pull/325),
  [`70b2ccb`](https://github.com/justmatias/rulepack/commit/70b2ccbc21eec101b5a8d02bac54b222c311ba6c))


## v0.31.15 (2026-12-13)

### Bug Fixes

- **lint**: Scan regular files that replace symlinks
  ([#324](https://github.com/justmatias/rulepack/pull/324),
  [`7a4e5c6`](https://github.com/justmatias/rulepack/commit/7a4e5c672c12cf348333b16db47c2a59a0531950))


## v0.31.14 (2026-12-13)

### Bug Fixes

- **init**: Append pre-commit hooks before a YAML document end
  ([#321](https://github.com/justmatias/rulepack/pull/321),
  [`bf1ffc0`](https://github.com/justmatias/rulepack/commit/bf1ffc070892887a9895eaf7d8fbd7825900d14f))


## v0.31.13 (2026-12-13)

### Bug Fixes

- **lint**: Treat invalid fixture paths literally
  ([#320](https://github.com/justmatias/rulepack/pull/320),
  [`17e5ff7`](https://github.com/justmatias/rulepack/commit/17e5ff74ec8f140e1a865ae094ad292ae1149c3f))

### Refactoring

- **engine**: Validate ast-grep stream output with pydantic
  ([#322](https://github.com/justmatias/rulepack/pull/322),
  [`a19f874`](https://github.com/justmatias/rulepack/commit/a19f8740d65746c251bac832bcf01efec60f84c7))


## v0.31.12 (2026-12-13)

### Bug Fixes

- **lint**: Scope changed scans to the active project
  ([#318](https://github.com/justmatias/rulepack/pull/318),
  [`2244948`](https://github.com/justmatias/rulepack/commit/2244948e9990b29249b0a0dc2dcd5df144ceece6))


## v0.31.11 (2026-12-13)

### Chores

- **lint**: Reject real clock reads in test modules
  ([#314](https://github.com/justmatias/rulepack/pull/314),
  [`0e47b97`](https://github.com/justmatias/rulepack/commit/0e47b97b388c65c322ddece918cfa9b144838b51))

### Continuous Integration

- Cache pre-commit hook environments in the lint job
  ([#311](https://github.com/justmatias/rulepack/pull/311),
  [`3c860c9`](https://github.com/justmatias/rulepack/commit/3c860c9bbe9a39cd2e31f586b179d74053ca2c49))

- Cancel superseded pull request runs ([#312](https://github.com/justmatias/rulepack/pull/312),
  [`aec9b6f`](https://github.com/justmatias/rulepack/commit/aec9b6f648b6f16bfd319e6b69d2b5b28b99bc1a))

- Enforce coverage only in the tests job ([#310](https://github.com/justmatias/rulepack/pull/310),
  [`339d02e`](https://github.com/justmatias/rulepack/commit/339d02e661207ec6270ca7193dc1500348c4bd3a))

- Lint version-specific hooks on each Python version
  ([#313](https://github.com/justmatias/rulepack/pull/313),
  [`5853e62`](https://github.com/justmatias/rulepack/commit/5853e62bc31928ba9da9740212ad3182fd3bd5c5))

- Name the runner OS in the pre-commit cache key
  ([#315](https://github.com/justmatias/rulepack/pull/315),
  [`f933cb0`](https://github.com/justmatias/rulepack/commit/f933cb0a384aa360f754dd8db53861a85e5c54eb))

- Run version-independent lint hooks on one Python version
  ([#313](https://github.com/justmatias/rulepack/pull/313),
  [`5853e62`](https://github.com/justmatias/rulepack/commit/5853e62bc31928ba9da9740212ad3182fd3bd5c5))

- Type-check with mypy on every supported Python version
  ([#313](https://github.com/justmatias/rulepack/pull/313),
  [`5853e62`](https://github.com/justmatias/rulepack/commit/5853e62bc31928ba9da9740212ad3182fd3bd5c5))

### Documentation

- **agents**: Cite lint and CI checks instead of restating them
  ([#314](https://github.com/justmatias/rulepack/pull/314),
  [`0e47b97`](https://github.com/justmatias/rulepack/commit/0e47b97b388c65c322ddece918cfa9b144838b51))

- **agents**: Trim agent rules that checks already enforce
  ([#314](https://github.com/justmatias/rulepack/pull/314),
  [`0e47b97`](https://github.com/justmatias/rulepack/commit/0e47b97b388c65c322ddece918cfa9b144838b51))

- **agents**: Verify documented examples before merging
  ([#314](https://github.com/justmatias/rulepack/pull/314),
  [`0e47b97`](https://github.com/justmatias/rulepack/commit/0e47b97b388c65c322ddece918cfa9b144838b51))

- **skills**: Defer to the repo pull request template in open-pr
  ([#314](https://github.com/justmatias/rulepack/pull/314),
  [`0e47b97`](https://github.com/justmatias/rulepack/commit/0e47b97b388c65c322ddece918cfa9b144838b51))

- **skills**: Name the repo's lint command in lean
  ([#314](https://github.com/justmatias/rulepack/pull/314),
  [`0e47b97`](https://github.com/justmatias/rulepack/commit/0e47b97b388c65c322ddece918cfa9b144838b51))

### Performance Improvements

- **packs**: Refresh each Git URL once when locking sources
  ([#316](https://github.com/justmatias/rulepack/pull/316),
  [`8115576`](https://github.com/justmatias/rulepack/commit/8115576b7d2fb7d5d70d37439ada36bffcaffa25))

### Refactoring

- **packs**: Build selected and source-linted packs in one place
  ([#317](https://github.com/justmatias/rulepack/pull/317),
  [`a82fbf7`](https://github.com/justmatias/rulepack/commit/a82fbf72e4e8934ac7dbb258721d75f80b0d90cb))


## v0.31.10 (2026-12-13)

### Bug Fixes

- **packs**: Validate locked sources and test Git argument handling
  ([#308](https://github.com/justmatias/rulepack/pull/308),
  [`52d02c3`](https://github.com/justmatias/rulepack/commit/52d02c3ce798bb9740da0ec3633629719ef61746))


## v0.31.9 (2026-12-13)

### Bug Fixes

- **packs**: Report invalid Git sources before fetching
  ([#305](https://github.com/justmatias/rulepack/pull/305),
  [`0464304`](https://github.com/justmatias/rulepack/commit/0464304436ec371f7968cba6b8a0877495096bd7))

### Chores

- **packs**: Upgrade rule sources ([#307](https://github.com/justmatias/rulepack/pull/307),
  [`9fd7ee0`](https://github.com/justmatias/rulepack/commit/9fd7ee0af61388ecdb13a98a7c1871c62faefc3f))

- **packs**: Upgrade rule sources ([#305](https://github.com/justmatias/rulepack/pull/305),
  [`0464304`](https://github.com/justmatias/rulepack/commit/0464304436ec371f7968cba6b8a0877495096bd7))

### Continuous Integration

- Check complexity and duplication against the PR base
  ([#307](https://github.com/justmatias/rulepack/pull/307),
  [`9fd7ee0`](https://github.com/justmatias/rulepack/commit/9fd7ee0af61388ecdb13a98a7c1871c62faefc3f))

- Publish Rulepack findings and check Python duplication
  ([#307](https://github.com/justmatias/rulepack/pull/307),
  [`9fd7ee0`](https://github.com/justmatias/rulepack/commit/9fd7ee0af61388ecdb13a98a7c1871c62faefc3f))

- Publish validated Rulepack findings to GitHub code scanning
  ([#307](https://github.com/justmatias/rulepack/pull/307),
  [`9fd7ee0`](https://github.com/justmatias/rulepack/commit/9fd7ee0af61388ecdb13a98a7c1871c62faefc3f))

- Replace the custom quality report with a required jscpd check
  ([#307](https://github.com/justmatias/rulepack/pull/307),
  [`9fd7ee0`](https://github.com/justmatias/rulepack/commit/9fd7ee0af61388ecdb13a98a7c1871c62faefc3f))


## v0.31.8 (2026-12-13)

### Bug Fixes

- **packs**: Show removed pins in update previews
  ([#293](https://github.com/justmatias/rulepack/pull/293),
  [`d937b02`](https://github.com/justmatias/rulepack/commit/d937b022e6c2550572cb0c7062e67990a0b8d263))

### Chores

- **packs**: Upgrade rule sources ([#293](https://github.com/justmatias/rulepack/pull/293),
  [`d937b02`](https://github.com/justmatias/rulepack/commit/d937b022e6c2550572cb0c7062e67990a0b8d263))

- **packs**: Upgrade rule sources ([#306](https://github.com/justmatias/rulepack/pull/306),
  [`468cb28`](https://github.com/justmatias/rulepack/commit/468cb280c49a9c9a6caa36db88c1efda05c3e475))

### Refactoring

- **config**: Describe model fields with Field descriptions
  ([#306](https://github.com/justmatias/rulepack/pull/306),
  [`468cb28`](https://github.com/justmatias/rulepack/commit/468cb280c49a9c9a6caa36db88c1efda05c3e475))


## v0.31.7 (2026-12-13)

### Bug Fixes

- **init**: Report invalid UTF-8 in edited and rule files
  ([#304](https://github.com/justmatias/rulepack/pull/304),
  [`a73dea5`](https://github.com/justmatias/rulepack/commit/a73dea5371a8f62d56bce5f846aa5b638cf42754))

### Testing

- **packs**: Check one behavior per UTF-8 test
  ([#304](https://github.com/justmatias/rulepack/pull/304),
  [`a73dea5`](https://github.com/justmatias/rulepack/commit/a73dea5371a8f62d56bce5f846aa5b638cf42754))


## v0.31.6 (2026-12-13)

### Bug Fixes

- **lint**: Deduplicate pack tests across overlapping directories
  ([#292](https://github.com/justmatias/rulepack/pull/292),
  [`9eb09e1`](https://github.com/justmatias/rulepack/commit/9eb09e1fffca5596bc24654397218dc651282b1a))

### Continuous Integration

- **lint**: Add unref hook to find unused Python definitions
  ([#299](https://github.com/justmatias/rulepack/pull/299),
  [`57286f3`](https://github.com/justmatias/rulepack/commit/57286f38691c173766c6a2fb22c63eab82d1db94))


## v0.31.5 (2026-12-13)

### Bug Fixes

- **config**: Report invalid UTF-8 in TOML inputs
  ([#294](https://github.com/justmatias/rulepack/pull/294),
  [`199f05a`](https://github.com/justmatias/rulepack/commit/199f05ac3877cdb04f256108a3068e68180f1cc3))


## v0.31.4 (2026-12-12)

### Bug Fixes

- **packs**: Let repaired packs replace unbuildable pins
  ([#291](https://github.com/justmatias/rulepack/pull/291),
  [`228483f`](https://github.com/justmatias/rulepack/commit/228483f91b8445ef7b41d859d9479705aae93a5f))


## v0.31.3 (2026-12-12)

### Performance Improvements

- **packs**: Refresh each Git URL once per upgrade
  ([#288](https://github.com/justmatias/rulepack/pull/288),
  [`329dfd9`](https://github.com/justmatias/rulepack/commit/329dfd9e12c4cbdd5708e09062e0cc7a19140098))

### Refactoring

- **packs**: Separate old pack loading from preview formatting
  ([#289](https://github.com/justmatias/rulepack/pull/289),
  [`efa692c`](https://github.com/justmatias/rulepack/commit/efa692cbf9d45e474841e1feb9f130f7685e2757))


## v0.31.2 (2026-12-12)

### Bug Fixes

- **lint**: Match scan exclusions consistently across scan modes
  ([#287](https://github.com/justmatias/rulepack/pull/287),
  [`6bc104b`](https://github.com/justmatias/rulepack/commit/6bc104bd0ba770daa6675c1357174b1ed636bb12))

- **packs**: Validate combined selections before saving changes
  ([#286](https://github.com/justmatias/rulepack/pull/286),
  [`8aeade8`](https://github.com/justmatias/rulepack/commit/8aeade84219986f9347224742bb3ac7541dedb93))


## v0.31.1 (2026-12-12)

### Bug Fixes

- **packs**: Build every proposed selection through load_packs
  ([#252](https://github.com/justmatias/rulepack/pull/252),
  [`cd02666`](https://github.com/justmatias/rulepack/commit/cd0266647cca90c1bd5d362cb98a91fdd06f926b))

### Chores

- Re-run the checks after the title fix ([#252](https://github.com/justmatias/rulepack/pull/252),
  [`cd02666`](https://github.com/justmatias/rulepack/commit/cd0266647cca90c1bd5d362cb98a91fdd06f926b))

- **packs**: Upgrade rule sources ([#268](https://github.com/justmatias/rulepack/pull/268),
  [`813fdc6`](https://github.com/justmatias/rulepack/commit/813fdc6017e6e2a12d86bdf560addaba5388ea19))

### Refactoring

- **config**: Distinguish setting origins from pack sources
  ([#268](https://github.com/justmatias/rulepack/pull/268),
  [`813fdc6`](https://github.com/justmatias/rulepack/commit/813fdc6017e6e2a12d86bdf560addaba5388ea19))

- **packs**: Centralize config edits for add, remove and upgrade
  ([#266](https://github.com/justmatias/rulepack/pull/266),
  [`4b7aeb5`](https://github.com/justmatias/rulepack/commit/4b7aeb55c7ea41286fd5ec7462d26d654074f712))

- **sgconfig**: Share checks lookup between lint and packs
  ([#267](https://github.com/justmatias/rulepack/pull/267),
  [`ba349ef`](https://github.com/justmatias/rulepack/commit/ba349ef78d55fa9be2b3b5f93e44d82626cebb8f))

### Testing

- **packs**: Cover the preview's old-pin and wildcard paths
  ([#252](https://github.com/justmatias/rulepack/pull/252),
  [`cd02666`](https://github.com/justmatias/rulepack/commit/cd0266647cca90c1bd5d362cb98a91fdd06f926b))


## v0.31.0 (2026-12-12)

### Bug Fixes

- **hooks**: Run rulepack test when the config or lock changes
  ([#265](https://github.com/justmatias/rulepack/pull/265),
  [`c0ef3e0`](https://github.com/justmatias/rulepack/commit/c0ef3e015f57fa703c8c534206b9a748d9cb61ff))

### Chores

- **lint**: Run mstack's python-review pack on rulepack
  ([#260](https://github.com/justmatias/rulepack/pull/260),
  [`4738bd5`](https://github.com/justmatias/rulepack/commit/4738bd5a24e9695cff4a7b52b04fdef06a9d0f23))

### Continuous Integration

- Let the SARIF format check pass when the scan has findings
  ([#257](https://github.com/justmatias/rulepack/pull/257),
  [`0861735`](https://github.com/justmatias/rulepack/commit/0861735b745c1cae11f6ddc5fe48a392a757d80b))

- Run rulepack on itself in one job with cached pack sources
  ([#262](https://github.com/justmatias/rulepack/pull/262),
  [`a1eaf7e`](https://github.com/justmatias/rulepack/commit/a1eaf7e2bc0c75cc0380644f9fbb9c0d9f670330))

- **hooks**: Check commit subjects with a commit-msg hook
  ([#264](https://github.com/justmatias/rulepack/pull/264),
  [`500b56d`](https://github.com/justmatias/rulepack/commit/500b56d9a83fa70d11874d946b50e91cfe0bcf71))

- **hooks**: Lint commit messages and PR titles with commitlint
  ([#264](https://github.com/justmatias/rulepack/pull/264),
  [`500b56d`](https://github.com/justmatias/rulepack/commit/500b56d9a83fa70d11874d946b50e91cfe0bcf71))

- **hooks**: Lint commit messages with commitlint instead of commitizen
  ([#264](https://github.com/justmatias/rulepack/pull/264),
  [`500b56d`](https://github.com/justmatias/rulepack/commit/500b56d9a83fa70d11874d946b50e91cfe0bcf71))

- **pr-title**: Check PR titles with the commitlint hook
  ([#264](https://github.com/justmatias/rulepack/pull/264),
  [`500b56d`](https://github.com/justmatias/rulepack/commit/500b56d9a83fa70d11874d946b50e91cfe0bcf71))

- **release**: Reject pull requests that edit release-owned files
  ([#259](https://github.com/justmatias/rulepack/pull/259),
  [`42fd169`](https://github.com/justmatias/rulepack/commit/42fd1698c72d2c4e17521dd89bca3c8b4387d8af))

### Documentation

- **agents**: Add an agent guide for contributors
  ([#253](https://github.com/justmatias/rulepack/pull/253),
  [`a35ccf9`](https://github.com/justmatias/rulepack/commit/a35ccf96c781896c65ee65f126df8b3403346285))

- **agents**: Add pydantic and test review rules
  ([#255](https://github.com/justmatias/rulepack/pull/255),
  [`79bed8c`](https://github.com/justmatias/rulepack/commit/79bed8cfd6e0ba705032726a04abfbe610130daa))

- **agents**: Add review and pull request skills for contributors
  ([#254](https://github.com/justmatias/rulepack/pull/254),
  [`5682246`](https://github.com/justmatias/rulepack/commit/56822466eb6de18a7ba2da0a5a577fe31ada136a))

- **agents**: Add review rules a reviewer checks by hand
  ([#253](https://github.com/justmatias/rulepack/pull/253),
  [`a35ccf9`](https://github.com/justmatias/rulepack/commit/a35ccf96c781896c65ee65f126df8b3403346285))

- **agents**: Drop stale .cursor rules claim from diff-review
  ([#256](https://github.com/justmatias/rulepack/pull/256),
  [`b2714de`](https://github.com/justmatias/rulepack/commit/b2714defc52aa5ec7cb26cf16b3d9f42e0f5d89c))

- **agents**: Move the contributor skills to .agents
  ([#254](https://github.com/justmatias/rulepack/pull/254),
  [`5682246`](https://github.com/justmatias/rulepack/commit/56822466eb6de18a7ba2da0a5a577fe31ada136a))

- **agents**: Point the agent guide at CONTRIBUTING for shared rules
  ([#258](https://github.com/justmatias/rulepack/pull/258),
  [`3b195af`](https://github.com/justmatias/rulepack/commit/3b195afbbf15b49fcb177b9377051874d33ef571))

- **specs**: Remove the planned-work specs and their links
  ([#253](https://github.com/justmatias/rulepack/pull/253),
  [`a35ccf9`](https://github.com/justmatias/rulepack/commit/a35ccf96c781896c65ee65f126df8b3403346285))

### Features

- **cli**: Move rule tests and fixtures to rulepack test
  ([#265](https://github.com/justmatias/rulepack/pull/265),
  [`c0ef3e0`](https://github.com/justmatias/rulepack/commit/c0ef3e015f57fa703c8c534206b9a748d9cb61ff))

### Refactoring

- Make internal signatures keyword-only ([#260](https://github.com/justmatias/rulepack/pull/260),
  [`4738bd5`](https://github.com/justmatias/rulepack/commit/4738bd5a24e9695cff4a7b52b04fdef06a9d0f23))

- **config**: Move the config command into the config package
  ([#263](https://github.com/justmatias/rulepack/pull/263),
  [`894ac04`](https://github.com/justmatias/rulepack/commit/894ac0405fb7e23146c545704ac216b3626ca006))

### Testing

- Make test, fixture and helper signatures keyword-only
  ([#260](https://github.com/justmatias/rulepack/pull/260),
  [`4738bd5`](https://github.com/justmatias/rulepack/commit/4738bd5a24e9695cff4a7b52b04fdef06a9d0f23))


## v0.30.1 (2026-12-12)

### Bug Fixes

- **config**: Fail when ast-grep rule inspection output is unrecognized
  ([#251](https://github.com/justmatias/rulepack/pull/251),
  [`c7a0ed2`](https://github.com/justmatias/rulepack/commit/c7a0ed273d5652090d2c227d61173b29d602378b))

### Continuous Integration

- **ast-grep**: Test both ends of the supported ast-grep range
  ([#251](https://github.com/justmatias/rulepack/pull/251),
  [`c7a0ed2`](https://github.com/justmatias/rulepack/commit/c7a0ed273d5652090d2c227d61173b29d602378b))

### Refactoring

- **lint**: Split open_sgconfig into a pure plan and a file writer
  ([#246](https://github.com/justmatias/rulepack/pull/246),
  [`b364aad`](https://github.com/justmatias/rulepack/commit/b364aadd63fb4a32ae601e6eac13672c1495133d))


## v0.30.0 (2026-12-12)

### Features

- **packs**: Select every pack of a source with <source>/*
  ([#244](https://github.com/justmatias/rulepack/pull/244),
  [`a2fee46`](https://github.com/justmatias/rulepack/commit/a2fee46d0b9bb26455964b12108419c923d2c245))

### Refactoring

- **packs**: Parse the source/pack name in one type
  ([#243](https://github.com/justmatias/rulepack/pull/243),
  [`e8c4749`](https://github.com/justmatias/rulepack/commit/e8c474958c12941c88af840845ecb6ad680c4dcb))

- **packs**: Reject malformed pack tables at the config boundary
  ([#243](https://github.com/justmatias/rulepack/pull/243),
  [`e8c4749`](https://github.com/justmatias/rulepack/commit/e8c474958c12941c88af840845ecb6ad680c4dcb))


## v0.29.3 (2026-12-11)

### Bug Fixes

- **engine**: Reject SARIF results without a region
  ([#245](https://github.com/justmatias/rulepack/pull/245),
  [`9acbd24`](https://github.com/justmatias/rulepack/commit/9acbd240f5b5cbe90e00b0079396cc45f3c361ed))

### Continuous Integration

- **bandit**: Report medium-severity findings
  ([#241](https://github.com/justmatias/rulepack/pull/241),
  [`ca5495c`](https://github.com/justmatias/rulepack/commit/ca5495c41a5370cfc80760b25fc92a54d829b5ff))

### Refactoring

- **lint**: Load packs and open the sgconfig in one call
  ([#240](https://github.com/justmatias/rulepack/pull/240),
  [`f8858d8`](https://github.com/justmatias/rulepack/commit/f8858d8bc10d27e9b16c254b074bcab1b81f3de2))

- **lint**: Share local sgconfig discovery with pack sources
  ([#242](https://github.com/justmatias/rulepack/pull/242),
  [`9bebcdc`](https://github.com/justmatias/rulepack/commit/9bebcdc4e0af4f5668544acbe7ad723e082d8dad))

### Testing

- **lint**: Cover a pack source whose checks_dir is missing
  ([#242](https://github.com/justmatias/rulepack/pull/242),
  [`9bebcdc`](https://github.com/justmatias/rulepack/commit/9bebcdc4e0af4f5668544acbe7ad723e082d8dad))


## v0.29.2 (2026-12-11)

### Bug Fixes

- **sgconfig**: Support platform-specific parser paths
  ([#223](https://github.com/justmatias/rulepack/pull/223),
  [`4905573`](https://github.com/justmatias/rulepack/commit/4905573fb0d665c5dc0e47bcb00d8aa5875544f7))

### Chores

- **typing**: Reject explicit Any in package code
  ([#227](https://github.com/justmatias/rulepack/pull/227),
  [`bc1636d`](https://github.com/justmatias/rulepack/commit/bc1636d74d66d5aafc5fc72c1e0e2b05ce7f1957))

### Refactoring

- **config**: Type raw TOML at the validation boundary
  ([#224](https://github.com/justmatias/rulepack/pull/224),
  [`5970dd4`](https://github.com/justmatias/rulepack/commit/5970dd41ff0528729aee770d88e4b512e32d5f4a))

- **lint**: Return pack selection from open_sgconfig
  ([#221](https://github.com/justmatias/rulepack/pull/221),
  [`b9c4e82`](https://github.com/justmatias/rulepack/commit/b9c4e82adb831b27e80fce58cab8fd871bfec97c))

- **typing**: Replace explicit Any with precise types
  ([#227](https://github.com/justmatias/rulepack/pull/227),
  [`bc1636d`](https://github.com/justmatias/rulepack/commit/bc1636d74d66d5aafc5fc72c1e0e2b05ce7f1957))


## v0.29.1 (2026-12-10)

### Bug Fixes

- **lint**: Report a malformed local sgconfig as a config error
  ([#220](https://github.com/justmatias/rulepack/pull/220),
  [`60b471d`](https://github.com/justmatias/rulepack/commit/60b471d9ce92237cf1c7f991ed6db78f2d394961))


## v0.29.0 (2026-12-10)

### Refactoring

- Remove the root GitHub Action ([#219](https://github.com/justmatias/rulepack/pull/219),
  [`d43d36f`](https://github.com/justmatias/rulepack/commit/d43d36fb2f6dc6ea24719f0bd6f9974413033dc0))


## v0.28.1 (2026-12-10)

### Bug Fixes

- **sgconfig**: Read only ast-grep's key spellings from the file
  ([#216](https://github.com/justmatias/rulepack/pull/216),
  [`44a58d8`](https://github.com/justmatias/rulepack/commit/44a58d8f77197b7bcc4fef4b967f5b4805cc0c23))

### Continuous Integration

- Run lint, tests and docs as parallel jobs
  ([#205](https://github.com/justmatias/rulepack/pull/205),
  [`579a660`](https://github.com/justmatias/rulepack/commit/579a660eab81d75dee242b2f230ac668a2f827d4))

- Run rule tests and fixture checks through pre-commit
  ([#205](https://github.com/justmatias/rulepack/pull/205),
  [`579a660`](https://github.com/justmatias/rulepack/commit/579a660eab81d75dee242b2f230ac668a2f827d4))

- **portability**: Run the Windows job on pull requests
  ([#214](https://github.com/justmatias/rulepack/pull/214),
  [`73b92d2`](https://github.com/justmatias/rulepack/commit/73b92d2efbb0c1bc6c049c9925d267102e64c4a6))

- **release**: Test the installed wheel before tagging
  ([#203](https://github.com/justmatias/rulepack/pull/203),
  [`b737a17`](https://github.com/justmatias/rulepack/commit/b737a170a9fd40ee3d45777c6ee3c82bceb90406))

### Refactoring

- **config**: Derive merge behavior from the settings model
  ([#206](https://github.com/justmatias/rulepack/pull/206),
  [`7cda29a`](https://github.com/justmatias/rulepack/commit/7cda29aa112656b0635b01caad33ca8409dee2f1))

- **config**: Narrow the checks-dir override
  ([#215](https://github.com/justmatias/rulepack/pull/215),
  [`0e93f85`](https://github.com/justmatias/rulepack/commit/0e93f8566df89b3e88b9689d1f747b3e0b5e668c))

- **engine**: Keep SARIF parsing with its schema
  ([#213](https://github.com/justmatias/rulepack/pull/213),
  [`ae97bc7`](https://github.com/justmatias/rulepack/commit/ae97bc74d6a106e69f5155b834a710c0be026ce5))

- **sgconfig**: Parse the ast-grep config in one place
  ([#216](https://github.com/justmatias/rulepack/pull/216),
  [`44a58d8`](https://github.com/justmatias/rulepack/commit/44a58d8f77197b7bcc4fef4b967f5b4805cc0c23))

### Testing

- Add property tests for patch paths and config merge
  ([#202](https://github.com/justmatias/rulepack/pull/202),
  [`9a43979`](https://github.com/justmatias/rulepack/commit/9a4397954f0d7ad668e4ac8e04e02ff4d5c5b522))

- Catch parser bugs that full branch coverage missed
  ([#202](https://github.com/justmatias/rulepack/pull/202),
  [`9a43979`](https://github.com/justmatias/rulepack/commit/9a4397954f0d7ad668e4ac8e04e02ff4d5c5b522))

- **hook**: Generate longer patches and paths with separators
  ([#202](https://github.com/justmatias/rulepack/pull/202),
  [`9a43979`](https://github.com/justmatias/rulepack/commit/9a4397954f0d7ad668e4ac8e04e02ff4d5c5b522))

- **sgconfig**: Cover a test config without testDir
  ([#216](https://github.com/justmatias/rulepack/pull/216),
  [`44a58d8`](https://github.com/justmatias/rulepack/commit/44a58d8f77197b7bcc4fef4b967f5b4805cc0c23))


## v0.28.0 (2026-12-10)

### Bug Fixes

- **lint**: Reject invalid rule IDs consistently
  ([#201](https://github.com/justmatias/rulepack/pull/201),
  [`fdaa8ab`](https://github.com/justmatias/rulepack/commit/fdaa8ab6758c9e02ef8b6fd723d3ddc14d12d28c))

### Build System

- Enforce config and hook import boundaries
  ([#200](https://github.com/justmatias/rulepack/pull/200),
  [`85282ac`](https://github.com/justmatias/rulepack/commit/85282ac5a980dfb157f441c6e1fb7e31ee1c9375))

### Chores

- **config**: Autoupdate pre-commit hooks ([#200](https://github.com/justmatias/rulepack/pull/200),
  [`85282ac`](https://github.com/justmatias/rulepack/commit/85282ac5a980dfb157f441c6e1fb7e31ee1c9375))

- **config**: Autoupdate pre-commit hooks ([#199](https://github.com/justmatias/rulepack/pull/199),
  [`5d3bf75`](https://github.com/justmatias/rulepack/commit/5d3bf759073ed04a0b8757bfb699dba1fae72a85))

### Continuous Integration

- **latency**: Give benchmark scripts a consistent module path
  ([#197](https://github.com/justmatias/rulepack/pull/197),
  [`3d2290f`](https://github.com/justmatias/rulepack/commit/3d2290f93f9ae85ff5deb6fbcaed0a9bc6d69e7b))

- **latency**: Require a baseline for confirmed regression alerts
  ([#197](https://github.com/justmatias/rulepack/pull/197),
  [`3d2290f`](https://github.com/justmatias/rulepack/commit/3d2290f93f9ae85ff5deb6fbcaed0a9bc6d69e7b))

### Refactoring

- **lint**: Split step messages from findings
  ([#198](https://github.com/justmatias/rulepack/pull/198),
  [`aad14b4`](https://github.com/justmatias/rulepack/commit/aad14b4a6060f634b6618f7efe0650c815248f9f))

### Testing

- **latency**: Remove reporter tests ([#197](https://github.com/justmatias/rulepack/pull/197),
  [`3d2290f`](https://github.com/justmatias/rulepack/commit/3d2290f93f9ae85ff5deb6fbcaed0a9bc6d69e7b))

- **lint**: Guard against ast-grep YAML loader regressions
  ([#199](https://github.com/justmatias/rulepack/pull/199),
  [`5d3bf75`](https://github.com/justmatias/rulepack/commit/5d3bf759073ed04a0b8757bfb699dba1fae72a85))

### Breaking Changes

- **lint**: Quote IDs that YAML reads as numbers or booleans. Rule documents without a non-empty
  string ID now fail when rulepack reads them.


## v0.27.6 (2026-12-10)

### Bug Fixes

- **init**: Protect planned files from partial writes
  ([#196](https://github.com/justmatias/rulepack/pull/196),
  [`3620bfa`](https://github.com/justmatias/rulepack/commit/3620bfa3e581ef3c7f697f3e1754c16fb0feea50))

### Chores

- **config**: Autoupdate pre-commit hooks ([#194](https://github.com/justmatias/rulepack/pull/194),
  [`c137600`](https://github.com/justmatias/rulepack/commit/c137600511abda485c421fe1158eeb2d45426a80))

### Refactoring

- **init**: Describe plan model fields with Field
  ([#194](https://github.com/justmatias/rulepack/pull/194),
  [`c137600`](https://github.com/justmatias/rulepack/commit/c137600511abda485c421fe1158eeb2d45426a80))

- **init**: Move file planning into init/plan.py
  ([#194](https://github.com/justmatias/rulepack/pull/194),
  [`c137600`](https://github.com/justmatias/rulepack/commit/c137600511abda485c421fe1158eeb2d45426a80))

- **init**: Separate file planning from the init command
  ([#194](https://github.com/justmatias/rulepack/pull/194),
  [`c137600`](https://github.com/justmatias/rulepack/commit/c137600511abda485c421fe1158eeb2d45426a80))

- **lint**: Read project rule files once in open_sgconfig
  ([#191](https://github.com/justmatias/rulepack/pull/191),
  [`42627dd`](https://github.com/justmatias/rulepack/commit/42627dd91610c655dbac5d3462215ee44dc0a959))

- **lint**: Simplify scan file selection ([#195](https://github.com/justmatias/rulepack/pull/195),
  [`1e0dcfb`](https://github.com/justmatias/rulepack/commit/1e0dcfb59f30f04dc74a32015c8e01fd63354136))


## v0.27.5 (2026-12-09)

### Bug Fixes

- **lint**: Reject findings from failed engine scans
  ([#193](https://github.com/justmatias/rulepack/pull/193),
  [`b43c184`](https://github.com/justmatias/rulepack/commit/b43c184eb2464967fd110678e40b5229d22a83a4))

### Chores

- **config**: Autoupdate pre-commit hooks ([#185](https://github.com/justmatias/rulepack/pull/185),
  [`f544d33`](https://github.com/justmatias/rulepack/commit/f544d3325fbda0e9c6b4d9413265f269a8f2fa0f))

- **packs**: Upgrade rule sources ([#189](https://github.com/justmatias/rulepack/pull/189),
  [`a9e13a1`](https://github.com/justmatias/rulepack/commit/a9e13a19c1b659657b2eb6f7db920a9cdda82a87))

### Continuous Integration

- Autoupdate pre-commit hooks on every pull request
  ([#185](https://github.com/justmatias/rulepack/pull/185),
  [`f544d33`](https://github.com/justmatias/rulepack/commit/f544d3325fbda0e9c6b4d9413265f269a8f2fa0f))

- Drop the mstack commit message check ([#185](https://github.com/justmatias/rulepack/pull/185),
  [`f544d33`](https://github.com/justmatias/rulepack/commit/f544d3325fbda0e9c6b4d9413265f269a8f2fa0f))

- Fail the hook autoupdate when a command fails
  ([#185](https://github.com/justmatias/rulepack/pull/185),
  [`f544d33`](https://github.com/justmatias/rulepack/commit/f544d3325fbda0e9c6b4d9413265f269a8f2fa0f))

- Run pre-commit autoupdate on PRs and drop stale checks
  ([#185](https://github.com/justmatias/rulepack/pull/185),
  [`f544d33`](https://github.com/justmatias/rulepack/commit/f544d3325fbda0e9c6b4d9413265f269a8f2fa0f))

- **latency**: Compare the newest runs when reports finish late
  ([#184](https://github.com/justmatias/rulepack/pull/184),
  [`325905e`](https://github.com/justmatias/rulepack/commit/325905edd16649eaa0c3590fe609e0f0a8ecb2c0))

### Refactoring

- **packs**: Keep pin rules in Lock and read the lock once
  ([#190](https://github.com/justmatias/rulepack/pull/190),
  [`63684c4`](https://github.com/justmatias/rulepack/commit/63684c4fd611f1056f16d535ec0742621d9c1d13))

- **packs**: Share the source catalog loader across pack callers
  ([#189](https://github.com/justmatias/rulepack/pull/189),
  [`a9e13a1`](https://github.com/justmatias/rulepack/commit/a9e13a19c1b659657b2eb6f7db920a9cdda82a87))

### Testing

- Drop the unused slow test marker ([#185](https://github.com/justmatias/rulepack/pull/185),
  [`f544d33`](https://github.com/justmatias/rulepack/commit/f544d3325fbda0e9c6b4d9413265f269a8f2fa0f))

- **lint**: Cover unquoted sgconfig test paths
  ([#192](https://github.com/justmatias/rulepack/pull/192),
  [`9b0af7f`](https://github.com/justmatias/rulepack/commit/9b0af7fc8a2d09f6ff269cfd165f1b85aff170b1))

- **lint**: Validate the sgconfig regression response
  ([#192](https://github.com/justmatias/rulepack/pull/192),
  [`9b0af7f`](https://github.com/justmatias/rulepack/commit/9b0af7fc8a2d09f6ff269cfd165f1b85aff170b1))


## v0.27.4 (2026-12-08)

### Bug Fixes

- **init**: Serialize checks_dir with tomlkit
  ([#181](https://github.com/justmatias/rulepack/pull/181),
  [`24ca47d`](https://github.com/justmatias/rulepack/commit/24ca47d97711c128071d82f551ffa858a10d9e43))

### Continuous Integration

- **latency**: Keep sustained regressions in one issue
  ([#183](https://github.com/justmatias/rulepack/pull/183),
  [`6cfdbc3`](https://github.com/justmatias/rulepack/commit/6cfdbc39d1023dd60165027385cf2038b1003c21))

- **release**: Pin python-semantic-release in a locked group
  ([#182](https://github.com/justmatias/rulepack/pull/182),
  [`c74e66f`](https://github.com/justmatias/rulepack/commit/c74e66f42d28fcbd6cdad04408ff2f99052228d4))


## v0.27.3 (2026-12-08)

### Chores

- **packs**: Upgrade rule sources ([#171](https://github.com/justmatias/rulepack/pull/171),
  [`32ca6fe`](https://github.com/justmatias/rulepack/commit/32ca6fe7eb03b98db2e0199c96a35421734a855d))

### Continuous Integration

- Keep macOS portability failures advisory ([#155](https://github.com/justmatias/rulepack/pull/155),
  [`6c48caf`](https://github.com/justmatias/rulepack/commit/6c48caf83c24d3cd070e2edbfaa605845173f946))

- Keep portability runner waits off pull requests
  ([#154](https://github.com/justmatias/rulepack/pull/154),
  [`74fb1e0`](https://github.com/justmatias/rulepack/commit/74fb1e015ba59f6f8eec467ab40e565dd9de8f24))

- Retain latency reports when macOS is unavailable
  ([#171](https://github.com/justmatias/rulepack/pull/171),
  [`32ca6fe`](https://github.com/justmatias/rulepack/commit/32ca6fe7eb03b98db2e0199c96a35421734a855d))

- **actions**: Ignore cancelled portability jobs
  ([#172](https://github.com/justmatias/rulepack/pull/172),
  [`74fb77a`](https://github.com/justmatias/rulepack/commit/74fb77a52aee0b4c6d34b947c64a40d84f91f467))

### Performance Improvements

- **lint**: Measure lint and hook phase latency
  ([#135](https://github.com/justmatias/rulepack/pull/135),
  [`61ac52d`](https://github.com/justmatias/rulepack/commit/61ac52dc025e66b7fc0f004653e830b104a9029f))

### Testing

- Remove latency and helper regression modules
  ([#171](https://github.com/justmatias/rulepack/pull/171),
  [`32ca6fe`](https://github.com/justmatias/rulepack/commit/32ca6fe7eb03b98db2e0199c96a35421734a855d))

- Skip transient Git locks when copying lint sandbox
  ([#171](https://github.com/justmatias/rulepack/pull/171),
  [`32ca6fe`](https://github.com/justmatias/rulepack/commit/32ca6fe7eb03b98db2e0199c96a35421734a855d))


## v0.27.2 (2026-12-08)

### Performance Improvements

- **hook**: Defer the lint CLI import to the scan subprocess
  ([#152](https://github.com/justmatias/rulepack/pull/152),
  [`2b36651`](https://github.com/justmatias/rulepack/commit/2b3665172872fc267ba12b011800addbc22a19fc))


## v0.27.1 (2026-12-08)

### Bug Fixes

- **packs**: Reuse the starting lockfile snapshot
  ([`7511f21`](https://github.com/justmatias/rulepack/commit/7511f210f023401859f0129d4873d5af5f4650a7))

### Documentation

- **lint**: Clarify changed-file API compatibility
  ([#151](https://github.com/justmatias/rulepack/pull/151),
  [`dc4693f`](https://github.com/justmatias/rulepack/commit/dc4693ff00764fd2fcf6747e48a219f9eb6196fe))


## v0.27.0 (2026-12-08)

### Bug Fixes

- **lint**: Preserve unquoted rule test directory names
  ([#148](https://github.com/justmatias/rulepack/pull/148),
  [`79df5eb`](https://github.com/justmatias/rulepack/commit/79df5ebef24de0b74f395680084f6fa26c98edc6))

### Build System

- Enforce package import boundaries ([#134](https://github.com/justmatias/rulepack/pull/134),
  [`16e80e6`](https://github.com/justmatias/rulepack/commit/16e80e608a53010be4990140c467a2cf0ea4b961))

### Features

- **cli**: Add a version command with lazy metadata lookup
  ([#133](https://github.com/justmatias/rulepack/pull/133),
  [`7cb1994`](https://github.com/justmatias/rulepack/commit/7cb1994f958aa75721d1c9741a507f2032b74552))

- **cli**: Add a version subcommand ([#133](https://github.com/justmatias/rulepack/pull/133),
  [`7cb1994`](https://github.com/justmatias/rulepack/commit/7cb1994f958aa75721d1c9741a507f2032b74552))

### Performance Improvements

- **cli**: Defer package version lookup until requested
  ([#133](https://github.com/justmatias/rulepack/pull/133),
  [`7cb1994`](https://github.com/justmatias/rulepack/commit/7cb1994f958aa75721d1c9741a507f2032b74552))

- **lint**: Resolve pack rule selection once
  ([#149](https://github.com/justmatias/rulepack/pull/149),
  [`09c02bd`](https://github.com/justmatias/rulepack/commit/09c02bd549dee01c7dbaaae5f30a566bb2497562))

### Refactoring

- Use public package imports across the repository
  ([#133](https://github.com/justmatias/rulepack/pull/133),
  [`7cb1994`](https://github.com/justmatias/rulepack/commit/7cb1994f958aa75721d1c9741a507f2032b74552))

- **cli**: Import the version action from its package
  ([#133](https://github.com/justmatias/rulepack/pull/133),
  [`7cb1994`](https://github.com/justmatias/rulepack/commit/7cb1994f958aa75721d1c9741a507f2032b74552))

### Testing

- Avoid overlapping fixture imports ([#137](https://github.com/justmatias/rulepack/pull/137),
  [`a776840`](https://github.com/justmatias/rulepack/commit/a776840909159da1a6951fe10f71f7d01ab96c9f))

- Copy a committed lint sandbox per test ([#137](https://github.com/justmatias/rulepack/pull/137),
  [`a776840`](https://github.com/justmatias/rulepack/commit/a776840909159da1a6951fe10f71f7d01ab96c9f))

- Flatten tests/rulepack into tests ([#132](https://github.com/justmatias/rulepack/pull/132),
  [`a568eca`](https://github.com/justmatias/rulepack/commit/a568ecacc4225659a803f6a113aabb3579bfe19e))

- Reuse published pack sources to speed up fixtures
  ([#138](https://github.com/justmatias/rulepack/pull/138),
  [`8f915be`](https://github.com/justmatias/rulepack/commit/8f915be3fd132cb464004bf824c2cf316fc0fd8b))

- Run CLI assertions in the pytest process ([#136](https://github.com/justmatias/rulepack/pull/136),
  [`45d2122`](https://github.com/justmatias/rulepack/commit/45d2122305bcad700334486383f7320138bcd910))

- Run the coverage suite in parallel ([#131](https://github.com/justmatias/rulepack/pull/131),
  [`6efc21d`](https://github.com/justmatias/rulepack/commit/6efc21df106943c337821b387d71179973b68423))

- **cli**: Follow repository rules for help tests
  ([#133](https://github.com/justmatias/rulepack/pull/133),
  [`7cb1994`](https://github.com/justmatias/rulepack/commit/7cb1994f958aa75721d1c9741a507f2032b74552))

- **cli**: Format the help startup regression
  ([#133](https://github.com/justmatias/rulepack/pull/133),
  [`7cb1994`](https://github.com/justmatias/rulepack/commit/7cb1994f958aa75721d1c9741a507f2032b74552))


## v0.26.0 (2026-12-07)

### Chores

- **packs**: Upgrade rule sources ([#126](https://github.com/justmatias/rulepack/pull/126),
  [`6d339f6`](https://github.com/justmatias/rulepack/commit/6d339f684d19bc694639005a321ae4d92dd03edf))

### Features

- **lint**: Write the scan's native SARIF report with --sarif
  ([#126](https://github.com/justmatias/rulepack/pull/126),
  [`6d339f6`](https://github.com/justmatias/rulepack/commit/6d339f684d19bc694639005a321ae4d92dd03edf))

### Refactoring

- Move write_text_atomically to rulepack.utils.io
  ([#126](https://github.com/justmatias/rulepack/pull/126),
  [`6d339f6`](https://github.com/justmatias/rulepack/commit/6d339f684d19bc694639005a321ae4d92dd03edf))

- Split commands into feature packages with a shared engine
  ([#130](https://github.com/justmatias/rulepack/pull/130),
  [`b7a4bb4`](https://github.com/justmatias/rulepack/commit/b7a4bb48de730b06acd259bb33a442840deb7beb))

- **lint**: Reuse write_text_atomically for the SARIF report
  ([#126](https://github.com/justmatias/rulepack/pull/126),
  [`6d339f6`](https://github.com/justmatias/rulepack/commit/6d339f684d19bc694639005a321ae4d92dd03edf))

### Testing

- **lint**: Compare SARIF ranges with JSON at every severity and staged
  ([#126](https://github.com/justmatias/rulepack/pull/126),
  [`6d339f6`](https://github.com/justmatias/rulepack/commit/6d339f684d19bc694639005a321ae4d92dd03edf))

- **lint**: Name the non-ASCII finding locations in a fixture
  ([#126](https://github.com/justmatias/rulepack/pull/126),
  [`6d339f6`](https://github.com/justmatias/rulepack/commit/6d339f684d19bc694639005a321ae4d92dd03edf))


## v0.25.0 (2026-12-07)

### Bug Fixes

- Use native coordinates for detailed diagnostics
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

- **hook**: Show the ast-grep error when a rule cannot load
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

### Chores

- **packs**: Upgrade rule sources ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

### Documentation

- List the hook notes flag in the reference
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

### Features

- Report precise match ranges in agent hooks
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

### Refactoring

- Simplify diagnostic formatting after review
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

- **lint**: Define scan modes as an enum ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

- **lint**: Parse match ranges once and pick fields at output
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

### Testing

- Cover one diagnostic output behavior per test
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

- Move test annotations out of the diagnostics change
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

- Require type annotations in test functions
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

- Require type annotations in test functions
  ([#125](https://github.com/justmatias/rulepack/pull/125),
  [`460e088`](https://github.com/justmatias/rulepack/commit/460e088a6a2d9ff2f53c0672b04ab7b41ea3af54))

- Type fixture callables with Callable instead of Protocols
  ([#123](https://github.com/justmatias/rulepack/pull/123),
  [`b1064d7`](https://github.com/justmatias/rulepack/commit/b1064d7e4ea9f1962f8874c5a266895934a5a577))

- Type fixture callables with Callable instead of Protocols
  ([#125](https://github.com/justmatias/rulepack/pull/125),
  [`460e088`](https://github.com/justmatias/rulepack/commit/460e088a6a2d9ff2f53c0672b04ab7b41ea3af54))


## v0.24.0 (2026-12-05)

### Bug Fixes

- **lint**: Run rule tests kept in test subfolders
  ([#124](https://github.com/justmatias/rulepack/pull/124),
  [`4a80054`](https://github.com/justmatias/rulepack/commit/4a800545cded4039a956787c8642c920235118ca))

### Chores

- **packs**: Upgrade rule sources ([#124](https://github.com/justmatias/rulepack/pull/124),
  [`4a80054`](https://github.com/justmatias/rulepack/commit/4a800545cded4039a956787c8642c920235118ca))

### Features

- **lint**: Require valid and invalid examples for exported checks
  ([#124](https://github.com/justmatias/rulepack/pull/124),
  [`4a80054`](https://github.com/justmatias/rulepack/commit/4a800545cded4039a956787c8642c920235118ca))

- **lint**: Run nested rule tests and let sources require examples
  ([#124](https://github.com/justmatias/rulepack/pull/124),
  [`4a80054`](https://github.com/justmatias/rulepack/commit/4a800545cded4039a956787c8642c920235118ca))

### Refactoring

- Write generated TOML with tomlkit and drop tomli-w
  ([#122](https://github.com/justmatias/rulepack/pull/122),
  [`2e5cf3a`](https://github.com/justmatias/rulepack/commit/2e5cf3a8a047a1eb8869bad2dedb1d562e86741b))

- **config**: Describe require_examples with a Field description
  ([#124](https://github.com/justmatias/rulepack/pull/124),
  [`4a80054`](https://github.com/justmatias/rulepack/commit/4a800545cded4039a956787c8642c920235118ca))


## v0.23.1 (2026-12-05)

### Performance Improvements

- **lint**: Read staged blobs with one git cat-file call
  ([#121](https://github.com/justmatias/rulepack/pull/121),
  [`5379ba5`](https://github.com/justmatias/rulepack/commit/5379ba5d9e5a98012d9d61d3bae844cb6d1acb90))


## v0.23.0 (2026-12-05)

### Build System

- **docs**: Install the locked docs dependencies on Read the Docs
  ([#111](https://github.com/justmatias/rulepack/pull/111),
  [`ba42839`](https://github.com/justmatias/rulepack/commit/ba4283912ae4b15a899d09ea8abe6a41c4037b58))

### Chores

- Remove the agent instruction files ([#72](https://github.com/justmatias/rulepack/pull/72),
  [`0346567`](https://github.com/justmatias/rulepack/commit/034656702291770a8f600c8fee3c86c68c3df89a))

- **packs**: Upgrade rule sources ([#116](https://github.com/justmatias/rulepack/pull/116),
  [`1c9b3d8`](https://github.com/justmatias/rulepack/commit/1c9b3d8afe8d0308690561c8f606ed9eb82726d4))

- **packs**: Upgrade rule sources ([#114](https://github.com/justmatias/rulepack/pull/114),
  [`72f350a`](https://github.com/justmatias/rulepack/commit/72f350a0bd93511830ca542c910c25b063378622))

- **packs**: Upgrade rule sources ([#69](https://github.com/justmatias/rulepack/pull/69),
  [`78314a5`](https://github.com/justmatias/rulepack/commit/78314a584d2cc1fd295895365ff46c17ba6a180e))

### Continuous Integration

- Cut releases on main instead of in each pull request
  ([#110](https://github.com/justmatias/rulepack/pull/110),
  [`0f725de`](https://github.com/justmatias/rulepack/commit/0f725deefc0b844da3d6c1d332bfb8995baadaed))

- Upgrade rule sources on pull requests instead of a schedule
  ([#69](https://github.com/justmatias/rulepack/pull/69),
  [`78314a5`](https://github.com/justmatias/rulepack/commit/78314a584d2cc1fd295895365ff46c17ba6a180e))

- Upgrade this repo's rule sources on a schedule
  ([#69](https://github.com/justmatias/rulepack/pull/69),
  [`78314a5`](https://github.com/justmatias/rulepack/commit/78314a584d2cc1fd295895365ff46c17ba6a180e))

- Upgrade this repo's rule sources on pull requests
  ([#69](https://github.com/justmatias/rulepack/pull/69),
  [`78314a5`](https://github.com/justmatias/rulepack/commit/78314a584d2cc1fd295895365ff46c17ba6a180e))

### Documentation

- Add a searchable Read the Docs site ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Add copy buttons and edit links to the site
  ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Give agent hooks their own page with Codex and Cursor setup
  ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Give pre-commit its own page ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Guide every setting a repo usually changes ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Guide writing checks that only one repo keeps
  ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Lead the README quick start with the generic setup
  ([#109](https://github.com/justmatias/rulepack/pull/109),
  [`7825beb`](https://github.com/justmatias/rulepack/commit/7825beb3a2e182aeadd104b19cd30eeea2539eba))

- List packs add and remove with the other pack commands
  ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Move upgrade notes from the reference to the migration page
  ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Open the site with what rulepack is and a complete first run
  ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- Pin the mstack examples to its latest release
  ([#74](https://github.com/justmatias/rulepack/pull/74),
  [`eeec4cb`](https://github.com/justmatias/rulepack/commit/eeec4cb45621f591e564db9d8af8dd98781a85a3))

- State the 100% coverage minimum ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

- State the fetch guarantees a pack source backend must keep
  ([#116](https://github.com/justmatias/rulepack/pull/116),
  [`1c9b3d8`](https://github.com/justmatias/rulepack/commit/1c9b3d8afe8d0308690561c8f606ed9eb82726d4))

- State which tags packs upgrade treats as versions
  ([#115](https://github.com/justmatias/rulepack/pull/115),
  [`8f3bc28`](https://github.com/justmatias/rulepack/commit/8f3bc28c8bbd4c32635e55744f81a9becd948277))

### Refactoring

- Remove unreachable branches ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

- Simplify pack selection and config discovery
  ([#73](https://github.com/justmatias/rulepack/pull/73),
  [`2126ae0`](https://github.com/justmatias/rulepack/commit/2126ae0a812974ffde5e2215b769320044b3e2bf))

- Trim redundant code found by a lean review
  ([#114](https://github.com/justmatias/rulepack/pull/114),
  [`72f350a`](https://github.com/justmatias/rulepack/commit/72f350a0bd93511830ca542c910c25b063378622))

- **action**: Move the upgrade action under .github/actions
  ([#120](https://github.com/justmatias/rulepack/pull/120),
  [`3d3b83b`](https://github.com/justmatias/rulepack/commit/3d3b83be0e6bb390c469baee47bfa6d45abc21b1))

- **config**: Stop directory lookup at the nearest config
  ([#73](https://github.com/justmatias/rulepack/pull/73),
  [`2126ae0`](https://github.com/justmatias/rulepack/commit/2126ae0a812974ffde5e2215b769320044b3e2bf))

- **packs**: Drop the manual lock file cleanup
  ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

- **packs**: Pass git sources with their type
  ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

- **packs**: Share pack selection parsing ([#73](https://github.com/justmatias/rulepack/pull/73),
  [`2126ae0`](https://github.com/justmatias/rulepack/commit/2126ae0a812974ffde5e2215b769320044b3e2bf))

- **packs**: Stage cache fetches in a TemporaryDirectory
  ([#118](https://github.com/justmatias/rulepack/pull/118),
  [`9ad8c3c`](https://github.com/justmatias/rulepack/commit/9ad8c3cda563de10653d5a8d626f9ab460fa2276))

### Testing

- Assert the lint result without a boolean literal
  ([#69](https://github.com/justmatias/rulepack/pull/69),
  [`78314a5`](https://github.com/justmatias/rulepack/commit/78314a584d2cc1fd295895365ff46c17ba6a180e))

- Cover a spent time budget without the real clock
  ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

- Cover every line and branch ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

- Name side effect fixtures after their action
  ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

- Require full line and branch coverage ([#71](https://github.com/justmatias/rulepack/pull/71),
  [`44a6f7b`](https://github.com/justmatias/rulepack/commit/44a6f7b090efb365c8701720cf98b189efa77eed))

### Breaking Changes

- **action**: Use justmatias/rulepack/.github/actions/upgrade@v0 instead of
  justmatias/rulepack/upgrade@v0.


## v0.22.0 (2026-12-03)

### Bug Fixes

- **action**: Push only when the pull request branch has not moved
  ([`26b3e57`](https://github.com/justmatias/rulepack/commit/26b3e57d8e1a43a0f4cf2dde5fd5343f37dbd9bc))

### Features

- **action**: Upgrade rule sources on each pull request
  ([`bfe7472`](https://github.com/justmatias/rulepack/commit/bfe747263fa181367b8763a5243ee23d1732df8a))

### Refactoring

- **action**: Let the checkout handle the branch and the token
  ([`9e1cda8`](https://github.com/justmatias/rulepack/commit/9e1cda8a22cb380f213d8a478bb494f010f92fb4))


## v0.21.0 (2026-12-03)

### Features

- **packs**: Add packs upgrade to move sources to newest versions
  ([`5616a63`](https://github.com/justmatias/rulepack/commit/5616a631a016f0e4f9ef515cfd072ef6d50d0771))

### Refactoring

- **lint**: Share file selection across staged and worktree scans
  ([#67](https://github.com/justmatias/rulepack/pull/67),
  [`0971275`](https://github.com/justmatias/rulepack/commit/09712751c991b96cb9be6179b066780302f39ce4))


## v0.20.0 (2026-12-02)

### Features

- **config**: Explain effective lint rules
  ([`ca28bf2`](https://github.com/justmatias/rulepack/commit/ca28bf27ffd5f4e80baa46e1beed74d3c8b4500b))


## v0.19.1 (2026-12-02)

### Bug Fixes

- **lint**: Scan staged files from the Git index
  ([`50ac7c9`](https://github.com/justmatias/rulepack/commit/50ac7c9860a00a68ab98c9219a4d2a714d5058bd))

### Testing

- **lint**: Move staged scan fixtures to conftest
  ([`394084c`](https://github.com/justmatias/rulepack/commit/394084c2fa252b3b1a50c432d08c0bbd64463263))


## v0.19.0 (2026-12-02)

### Bug Fixes

- **lint**: Require findings for each invalid fixture
  ([#58](https://github.com/justmatias/rulepack/pull/58),
  [`f329887`](https://github.com/justmatias/rulepack/commit/f3298874cd1888b21a156a0a3a08461d85f45fad))

- **lint**: Scan all supported languages by default
  ([#59](https://github.com/justmatias/rulepack/pull/59),
  [`c318dfd`](https://github.com/justmatias/rulepack/commit/c318dfd9439cf9e5b63b1844d124b1c5f5bcf330))

### Features

- **packs**: Preview selected rule changes before updating pins
  ([`c9cd8bc`](https://github.com/justmatias/rulepack/commit/c9cd8bcbb1873b262321f8152aea7b5e973d04c3))


## v0.18.2 (2026-12-02)

### Bug Fixes

- **lint**: Scan all supported languages by default
  ([`d328072`](https://github.com/justmatias/rulepack/commit/d3280726e73e45df51832a7cb3c87296a3c058c3))


## v0.18.1 (2026-12-02)

### Bug Fixes

- **lint**: Require findings for each invalid fixture
  ([`d10999f`](https://github.com/justmatias/rulepack/commit/d10999f1708c97029f5e80e368b93f3ad1cfecd8))


## v0.18.0 (2026-12-02)

### Bug Fixes

- **action**: Avoid duplicate validation in both mode
  ([`1fa0606`](https://github.com/justmatias/rulepack/commit/1fa0606ea61f33d56c9ba4716a0f392a48a7a3fd))

- **lint**: Fail on warnings and scan the repository once
  ([`3c906e2`](https://github.com/justmatias/rulepack/commit/3c906e219ff4634647fea6ac93425ccd0dd103d0))


## v0.17.0 (2026-12-01)

### Features

- **hooks**: Support personal lint rules
  ([`8f47b0d`](https://github.com/justmatias/rulepack/commit/8f47b0d5eabce6fbc1ca62b54067a3dc2ed8cce4))

### Testing

- **hooks**: Use action fixtures for personal rules
  ([`40a0fb7`](https://github.com/justmatias/rulepack/commit/40a0fb7037508d562be94524048a3a5b37ad43a2))


## v0.16.0 (2026-11-30)

### Features

- **packs**: Manage pack selections from the CLI
  ([`924d238`](https://github.com/justmatias/rulepack/commit/924d238bb0b51e0c65f5d3383a5f22aa525473ba))

### Refactoring

- **packs**: Simplify source-only pack listing
  ([`6a9c259`](https://github.com/justmatias/rulepack/commit/6a9c25969a3a238e8a9438006400e8631dab0996))


## v0.14.1 (2026-11-30)

### Bug Fixes

- **init**: Verify the repository layout after setup
  ([`604ae19`](https://github.com/justmatias/rulepack/commit/604ae19587e59dbf8edc3158a90f64327f7e0cb8))

### Documentation

- Remove stale import-linter support claims
  ([`f063828`](https://github.com/justmatias/rulepack/commit/f0638289dba8c6c58b23e39f0b0a729b8d35eabc))

### Features

- **lint**: Find the repo's checks from checks_dir, without an sgconfig
  ([#46](https://github.com/justmatias/rulepack/pull/46),
  [`195e964`](https://github.com/justmatias/rulepack/commit/195e964be6e1ae96679ae3c78fa3fa9262fc8c7d))

### Refactoring

- **config**: Drop the sgconfig key in favor of checks_dir
  ([#46](https://github.com/justmatias/rulepack/pull/46),
  [`195e964`](https://github.com/justmatias/rulepack/commit/195e964be6e1ae96679ae3c78fa3fa9262fc8c7d))

### Breaking Changes

- **config**: `sgconfig` in .rulepack.toml is now an unknown key, and `rulepack config --sgconfig`
  is replaced by `--checks-dir`.


## v0.15.0 (2026-11-30)

### Features

- **lint**: Find the repo's checks from checks_dir, without an sgconfig
  ([`64fcea9`](https://github.com/justmatias/rulepack/commit/64fcea9d6dadaab1a048933ae3001d48383a2d1b))

### Refactoring

- **config**: Drop the sgconfig key in favor of checks_dir
  ([`068b3e8`](https://github.com/justmatias/rulepack/commit/068b3e8b969daf62c4c4d6dd2224428d32318dbb))

### Breaking Changes

- **config**: `sgconfig` in .rulepack.toml is now an unknown key, and `rulepack config --sgconfig`
  is replaced by `--checks-dir`.


## v0.14.0 (2026-11-29)

### Features

- **lint**: Declare invalid fixtures once and check that they fail
  ([`700caec`](https://github.com/justmatias/rulepack/commit/700caecfd85611d5d03a37f1568316260350dd2e))

### Refactoring

- **lint**: Share one config rewrite across the fixtures tests
  ([`ab03307`](https://github.com/justmatias/rulepack/commit/ab0330724069c1cc9dc1e275fc4940fb866ec2a6))


## v0.13.1 (2026-11-29)

### Bug Fixes

- **packs**: Discover checks through the source sgconfig
  ([`b3fbe16`](https://github.com/justmatias/rulepack/commit/b3fbe1636c68c604d7c805f2ae304b0761e13af4))

### Testing

- Shrink the sample repo to two neutral checks
  ([#44](https://github.com/justmatias/rulepack/pull/44),
  [`ac12c27`](https://github.com/justmatias/rulepack/commit/ac12c27c40c256798cbdd22a40822c24dec08e7a))


## v0.13.0 (2026-11-29)

### Build System

- Lint this repo through the mstack source ([#32](https://github.com/justmatias/rulepack/pull/32),
  [`67b8c4d`](https://github.com/justmatias/rulepack/commit/67b8c4d4150400964983a6ac50e96a26b08808ec))

- Lint this repo with mstack's published packs
  ([#32](https://github.com/justmatias/rulepack/pull/32),
  [`67b8c4d`](https://github.com/justmatias/rulepack/commit/67b8c4d4150400964983a6ac50e96a26b08808ec))

### Documentation

- Describe the checks folder question rulepack init asks
  ([#42](https://github.com/justmatias/rulepack/pull/42),
  [`8051fff`](https://github.com/justmatias/rulepack/commit/8051fff7ff93d171ed8c0347ce36b963cbcbdebf))

- Lead the README with a guide to integrating rulepack
  ([#42](https://github.com/justmatias/rulepack/pull/42),
  [`8051fff`](https://github.com/justmatias/rulepack/commit/8051fff7ff93d171ed8c0347ce36b963cbcbdebf))

- Pin the README's pre-commit rev and close the guide's gaps
  ([#42](https://github.com/justmatias/rulepack/pull/42),
  [`8051fff`](https://github.com/justmatias/rulepack/commit/8051fff7ff93d171ed8c0347ce36b963cbcbdebf))

### Features

- **lint**: Validate a source's own packs.toml
  ([`a03d124`](https://github.com/justmatias/rulepack/commit/a03d12424c6278677f303e546d7ed79b04a984ee))

### Refactoring

- **lint**: Import sibling modules relatively
  ([`90adb77`](https://github.com/justmatias/rulepack/commit/90adb7716a9c92615b846a5cd0eb9f47ccc7e9b7))

### Testing

- Parametrize the unknown-key cases through a fixture
  ([#32](https://github.com/justmatias/rulepack/pull/32),
  [`67b8c4d`](https://github.com/justmatias/rulepack/commit/67b8c4d4150400964983a6ac50e96a26b08808ec))


## v0.12.0 (2026-11-28)

### Documentation

- Add the community health files and move maintainer notes
  ([#38](https://github.com/justmatias/rulepack/pull/38),
  [`a536156`](https://github.com/justmatias/rulepack/commit/a5361568c13f14c29f31349685c41cd13d2bb044))


## v0.11.0 (2026-11-28)

### Bug Fixes

- **init**: Lock the requested sources at the repository root
  ([`e91dfbb`](https://github.com/justmatias/rulepack/commit/e91dfbbbf300ed36562fcde95cc8f84ed818f0d1))

### Features

- **init**: Declare and lock pack sources with --source
  ([`9cf8823`](https://github.com/justmatias/rulepack/commit/9cf882323a80a898e77e1fdbe17313ba15a02977))

### Refactoring

- **init**: Count source names in a single pass
  ([`b878d7a`](https://github.com/justmatias/rulepack/commit/b878d7ac4286ba676d8a213eef39ce45e74f884d))


## v0.10.0 (2026-11-28)

### Bug Fixes

- **lint**: Discover pack rule tests by ID
  ([`1fb8cae`](https://github.com/justmatias/rulepack/commit/1fb8cae8433a7e49739d6b291b777fc13351cbf0))

- **lint**: Name the file when a pack rule has no id
  ([`046366b`](https://github.com/justmatias/rulepack/commit/046366b415e0716ab1b8804ddee21c7efa593a77))

- **lint**: Name the file when a pack rule test is not a mapping
  ([`6ff9bab`](https://github.com/justmatias/rulepack/commit/6ff9bab6048003cb5b54b353f5672f91e0512f68))

- **lint**: Read the packs' rule tests only when the test step runs
  ([`bf94def`](https://github.com/justmatias/rulepack/commit/bf94defd185a56c8520eb96e9d60e1f7b765453c))

- **lint**: Reject an empty pack rule instead of skipping it
  ([`0c76845`](https://github.com/justmatias/rulepack/commit/0c768452f97a93ddbfccdc406142b9c374dafbe4))

### Features

- **lint**: Run the selected packs' checks and rule tests
  ([`b5c8585`](https://github.com/justmatias/rulepack/commit/b5c85855d98f64db8aec091a46d231d221312c90))

### Refactoring

- **packs**: Use the source resolver directly
  ([`aed36b3`](https://github.com/justmatias/rulepack/commit/aed36b33216828dee3a95f6419869cf838f5537f))

### Testing

- **lint**: Check the error names the broken rule test file
  ([`19cf280`](https://github.com/justmatias/rulepack/commit/19cf2802349ab5807a1f4dad0b607ce4b8087858))

- **lint**: Use the shared CLI fixture for pack tests
  ([`d22f380`](https://github.com/justmatias/rulepack/commit/d22f3802af2c66f96f2ba645fcc384caec645e70))


## v0.9.0 (2026-11-28)

### Bug Fixes

- **packs**: List a commit only for a source that is still git
  ([`35f7848`](https://github.com/justmatias/rulepack/commit/35f784805e90528c22fb081d5790772b6fafb06d))

- **packs**: Validate pins and keep named updates scoped
  ([`e1233cd`](https://github.com/justmatias/rulepack/commit/e1233cd124d72309596fa1c6b9813e4772e84692))

- **packs**: Write the lock with a real TOML writer
  ([`2ba6a9f`](https://github.com/justmatias/rulepack/commit/2ba6a9f4502bdbcbe30b25f5e99f6afedb6cd2d7))

- **packs**: Write the lock with LF line endings on every OS
  ([`9c06e88`](https://github.com/justmatias/rulepack/commit/9c06e88e73951602cb126bd7bf61ce51b0361070))

### Features

- **packs**: Lock, update and list pack sources
  ([`0333222`](https://github.com/justmatias/rulepack/commit/03332221054371f110c54ef32b47a700cfc4fb0c))

### Refactoring

- **config**: Split pack sources into git and path models
  ([`bc72750`](https://github.com/justmatias/rulepack/commit/bc7275049497c1ee5aa1b315b1ce77bb70a8d5ae))

- **packs**: Keep each lock and fetch decision in one place
  ([`7b0444a`](https://github.com/justmatias/rulepack/commit/7b0444a5acbe4462201d085a056914a23cf6e7a4))

### Testing

- Import the git helpers from their shared module
  ([`21a2343`](https://github.com/justmatias/rulepack/commit/21a23430311478d19b171542a48a3c8def483119))

- **packs**: Cover a lock whose ref no longer matches the config
  ([`0c585a3`](https://github.com/justmatias/rulepack/commit/0c585a3c2efeb4aaa42cd6cfc315266024309b74))

- **packs**: Cover a locked commit that no ref points at any more
  ([`c8bebfb`](https://github.com/justmatias/rulepack/commit/c8bebfb22dd7a432dc5b6f5b938cf21612686f22))

- **packs**: Drop an unused argument from the force-push test
  ([`abb1ba4`](https://github.com/justmatias/rulepack/commit/abb1ba43313ab68be5eae9718269e2bc028b78cc))


## v0.8.0 (2026-11-28)

### Build System

- Replace the Makefile with poethepoet tasks ([#35](https://github.com/justmatias/rulepack/pull/35),
  [`8add303`](https://github.com/justmatias/rulepack/commit/8add3032b9cc612d17282c3fcdc7397314da17df))

### Chores

- **ci**: Prepare rulepack releases for PyPI ([#27](https://github.com/justmatias/rulepack/pull/27),
  [`a2089cd`](https://github.com/justmatias/rulepack/commit/a2089cd3197a8dbdc3a8c1a60c85f3ee666b4dd0))

### Documentation

- Describe the commands that work today ([#34](https://github.com/justmatias/rulepack/pull/34),
  [`583c2b2`](https://github.com/justmatias/rulepack/commit/583c2b2b786b4ea663756949ec40a53124b97408))

- Document installing rulepack from PyPI ([#28](https://github.com/justmatias/rulepack/pull/28),
  [`de0da11`](https://github.com/justmatias/rulepack/commit/de0da111b095fa52ed8f675e3ecee2ad36f93008))

- Document rulepack's commands and remove the migration spec
  ([#7](https://github.com/justmatias/rulepack/pull/7),
  [`f4aaca9`](https://github.com/justmatias/rulepack/commit/f4aaca93924c95f807c57156bbff1236f1d44b85))

- Explain why rulepack exists ([#34](https://github.com/justmatias/rulepack/pull/34),
  [`583c2b2`](https://github.com/justmatias/rulepack/commit/583c2b2b786b4ea663756949ec40a53124b97408))

### Features

- **init**: Write poe tasks instead of Make targets
  ([`314b14a`](https://github.com/justmatias/rulepack/commit/314b14a1622d14620fcd3264e766f01fd4194255))

### Breaking Changes

- **init**: `rulepack init --makefile` is gone; use `--poe`.


## v0.7.0 (2026-11-28)

### Features

- **hooks**: Run checks while agents edit with rulepack hook
  ([`ee7526c`](https://github.com/justmatias/rulepack/commit/ee7526c5e5c2eafc56fff5c6cd937c61db02ee53))

### Refactoring

- **hooks**: Check the hook config once before selecting files
  ([`4542e36`](https://github.com/justmatias/rulepack/commit/4542e3612b7419c0c02f1d04ffe95cbc3b2bb97d))

- **hooks**: Handle hook errors once in main
  ([`85facef`](https://github.com/justmatias/rulepack/commit/85facef5dd706d380ce7280fd08f521c5c7b88ac))

- **hooks**: Parse payload paths as Path fields
  ([`963fe87`](https://github.com/justmatias/rulepack/commit/963fe87738731c434b514357d6442c4a9cc8e1a5))

- **hooks**: Validate hook input and name functions by action
  ([`10d3a41`](https://github.com/justmatias/rulepack/commit/10d3a41d24bd202da8cc28ac0971dfd488d9bcb6))

### Testing

- **hooks**: Apply the temp directory isolation with usefixtures
  ([`0b86e7a`](https://github.com/justmatias/rulepack/commit/0b86e7a6c1acdb56db26b2bf7454f86419775f60))

- **hooks**: Give each hook test one behavior and fixture-driven cases
  ([`a4a223f`](https://github.com/justmatias/rulepack/commit/a4a223fe087ebfc957955c6ef14c8bd374b9b318))

- **hooks**: Provide the bare-except source as a fixture
  ([`bdcc48c`](https://github.com/justmatias/rulepack/commit/bdcc48c6d647d0bc14ac71b4a5666264e5457887))

- **hooks**: Share config and unscanned-file setup in fixtures
  ([`e67b1ee`](https://github.com/justmatias/rulepack/commit/e67b1eeede99d1995e31d09e7a8e094cf7f3e1e0))


## v0.6.0 (2026-11-27)

### Documentation

- **specs**: Record the config-only init and close its open question
  ([`3d08a02`](https://github.com/justmatias/rulepack/commit/3d08a023a30421101fae6963aef3a000750576a9))

### Features

- **config**: Default the checks folder to lint/
  ([`9c624fb`](https://github.com/justmatias/rulepack/commit/9c624fb2cdde60c7fd3795c6a75d566774cd0bbb))

- **init**: Ask a person at a terminal whether to keep checks locally
  ([`002975b`](https://github.com/justmatias/rulepack/commit/002975bb788a51a47d0d82ebe35b496f6a2234c3))

- **init**: Write only .rulepack.toml unless --checks-dir is given
  ([`0c95a42`](https://github.com/justmatias/rulepack/commit/0c95a42c915cd7b4c9ca31bd47d16885b8c332f6))

- **lint**: Skip the ast-grep steps when the repo has no local checks
  ([`02a6041`](https://github.com/justmatias/rulepack/commit/02a6041f66629e89e0203252f818ea21f4032902))


## v0.5.0 (2026-11-27)

### Bug Fixes

- **init**: Report a malformed pre-commit config instead of crashing
  ([`a0d3f16`](https://github.com/justmatias/rulepack/commit/a0d3f16949f110bb9eb2ea96ce94855477eb67ed))

### Features

- **init**: Scaffold the rules-as-checks layout with rulepack init
  ([`f4fa135`](https://github.com/justmatias/rulepack/commit/f4fa13520a49ab00ffa8a38e1bc022d9ed94c7eb))

### Refactoring

- **init**: Check the existing layout paths directly
  ([`fc056f5`](https://github.com/justmatias/rulepack/commit/fc056f53a961c8c10e4a8c6c6b5200af82ad230e))


## v0.4.0 (2026-11-26)

### Features

- Publish the checks as pre-commit hooks and a GitHub Action
  ([`aba1b19`](https://github.com/justmatias/rulepack/commit/aba1b19aa8c492485f0aa6f4f629f0bb0902f23d))

### Testing

- Remove the pre-commit hooks tests
  ([`f04f41b`](https://github.com/justmatias/rulepack/commit/f04f41be83d20117db67ab772d751d6740286798))


## v0.3.0 (2026-11-26)

### Features

- **lint**: Run the rule tests, scan and imports with rulepack lint
  ([`7e20ef0`](https://github.com/justmatias/rulepack/commit/7e20ef088fba92cea11482d65fa4bb713099f5c3))

### Refactoring

- **lint**: Name functions for their action and type scan findings
  ([`46f94c7`](https://github.com/justmatias/rulepack/commit/46f94c7f6aa3b9fd4ca9744885742025c538f678))


## v0.2.0 (2026-11-26)

### Refactoring

- Remove the exceptions command
  ([`0cdc857`](https://github.com/justmatias/rulepack/commit/0cdc857e580c18aa8b5824891b665df60d53ebf6))

- **cli**: Import importlib.metadata directly
  ([`c5c5f7d`](https://github.com/justmatias/rulepack/commit/c5c5f7ddc61cc5249e3a759eb589a4705cd80117))

- **config**: Drop the keys that only guards and prose rules read
  ([`811c74c`](https://github.com/justmatias/rulepack/commit/811c74c0f3a28622162f53075facf3f2c43b4932))

- **config**: Read the config file where it is found
  ([`8246789`](https://github.com/justmatias/rulepack/commit/82467892016474432dfdd37896fa2b6ae2fe072e))

- **config**: Split the config module into a package
  ([`6e8f1af`](https://github.com/justmatias/rulepack/commit/6e8f1af45392b03ebe6ee4177db4cfa5d37726a4))


## v0.1.0 (2026-11-26)

- Initial Release

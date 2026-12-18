# AEL 0.3.0 evidence for #229

This branch archives observations only. No product or CI changes. The clean [spec commit](https://github.com/justmatias/rulepack/tree/ac9dac7/.ael) starts at e68f40b. The [inventory](inventory.md), [review sample and historical replay](review.md), [detection matrix](matrix.md) and [timings](timings.md) document the comparisons.

## Gate

Setup used the existing 0.3.0 Windows binary. Four steps after installation were setup with skills disabled, authoring the model and website exclusion, pinning and checking. The first setup indexed two unowned website files, so the Python experiment excludes that tree. Only four spec files were tracked. The [pin](pin.txt), [check](check.txt) and [control diff](diff.txt) show the result. The control and restored CI trees match.

The prose invariant missed direct calls. [Label trial](labels.txt) compares a pinned block with the [builder rule](builder.yml). Both caught a bypass in that block. Only the rule caught one in a different block. Only the label flagged a local variable rename. The rule assumes any enclosing function named build_packs is authorized and any receiver with that method is relevant. These are trial results, not a general call-graph guarantee.

[Structural queries](alternatives.txt) list the pattern, search exit and match count. An exact signature and a specific missing assertion could be guarded by requiring their match. The lock assertion occurred twice before removal and once after. A simple presence check would miss that loss. [Additional trials](labels.txt) include a Python signature bind, the mock, socket and inline fixture searches. The fixture search also matched an unrelated call in the control. Exact expressions are examples, not general detection of ineffective tests.

## Review and hygiene

[Scan](scan.txt) found 16 pack files. [Contract](contract.txt) displayed the obligation and both test names. [History](history.txt) returned the rationale written into the spec. [Vet](vet.txt) reported five crossing relationships that were not modeled as dependencies, including legitimate command imports. The input spec intentionally makes no duplicate import forbids.

Of 15 historical pairs, diff suggested relevant builder review for #503 and #514. It also suggested both tests for #508, a move of example-discovery helpers. #504 flagged three deleted init files as unowned. Treating each flagged PR as one review prompt gives two useful and two noisy prompts, eleven quiet. None established a new behavior defect. Vet found one actual historical ownership gap on #503. All 15 snapshots had five divergences, 75 observations of the same five relationships, zero confirmed dependency violations. Six snapshots showed co-change groups. These are descriptive, not 75 separate bugs. [Historical outputs](review.md) include all 15 pairs.

With the current file-qualified anchor, re-pinning failed on six older trees and nine needed no edits. [Removing the file qualifier](portable.txt) let all 15 pin. The first six needed the old symbol path and the final nine needed the new one. That is one path transition across 14 adjacent snapshots, at #514. An [intentional signature change](repin.diff) changed one hash, took [0.94 s](repin.txt) to pin and [1.01 s](accepted.txt) to recheck locally.

## Agent editing

The same scripted patches ran twice against the same clean spec, once directly and once after contract with synthetic Claude Code PostToolUse and Stop events. Windows required a process-local XDG_STATE_HOME. No agent configuration was installed. A block is a JSON decision even when the hook exits zero.

- [Rename alone](rename-unaided.txt) and [with guidance](rename-assisted.txt). Both left one signature violation. The hook requested a block on edit and stop.
- [Loop alone](loop-unaided.txt) and [with guidance](loop-assisted.txt). Both left one policy violation. The hook was silent and strict checking passed.
- [Watch](watch.txt) ran through initial check, edit and restoration before termination. It reported signature drift in 89.8 ms and cleared it in 71.6 ms.

The script did not respond to guidance. This measures feedback and detection, not whether a human or model would follow advice. No reduction in authored violations is claimed.

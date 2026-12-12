# First-edit guidance experiment

## Protocol frozen before collection

Start at 329dfd9e12c4cbdd5708e09062e0cc7a19140098 with ast-grep 0.51.3
and local Ollama qwen3:4b (359d7dd4bcda), thinking off, temperature 0.7.
Generate a Python sequence literal for squares or reversed names. Accept
a list or tuple of exactly the requested values and types, independently
of the project's tuple convention. Never execute generated code.

Collect one reactive-only calibration per family (seed 0), then four
paired repetitions per family (seeds 1 through 4), alternating arm order
by seed. Allow three generations of 96 tokens each, 60 seconds per
generation and 10 per scan. Freeze CLI JSON finding messages and the
task check for both arms. Count one opportunity per scanned session,
one violation episode per affected task and one cycle per retry.
Measure time to first independent pass, total wall time, input and output
tokens, first scan failures, first clean rescan and unresolved sessions.

Require exact scan parity, at least 20% fewer median retries or a 10 point
drop in first failures, no loss in success or increase in median time to
pass, at most 5% more tokens and warm p95 lookup within 100 ms. This small
pilot cannot justify rollout. Defer history until static guidance passes
and independent reactive training and held-out trials are available.

We amended calibration before paired trials because the installed Qwen template
produced prose with both the default and explicit chat formats. Retain
these as failed feasibility runs. Restart calibration and use local
llama3.2:1b (baf6a787fdff) for every comparison, same tasks and limits.

## Reproduce locally

With the named Llama model served on loopback by Ollama, run
`uv run --frozen python scripts/evaluate_guidance.py`. This opts in
only for synthetic tasks. The script prints one JSON object per session.
It deletes the temporary project on exit and saves no session log.
If capturing output, discard it within 30 days. Task index, seed and arm
identify a session within one run. Ignore seed zero for comparisons.

The harness calls `query_guidance` before requesting the first edit.
It resolves the project, pack selections and optional personal rule
directory through the normal merged config and checks native active IDs.
The experiment uses only its fixed project rule and leaves personal rules
out of both arms. The query requires the exact language spelling `Python` and skips ambiguous IDs, custom language mappings,
rules with file filters, and missing or oversized notes. Python path
candidacy says nothing about whether the AST will match. Take up to three
notes by ascending ID, with origin and pack pin, as JSON data. The 260
ASCII byte limit plus the prompt label bounds the addition below 300
tokens even at one token per byte. No cache or production hook is installed.

A scan records a boolean per completed edit. Count any true once per
session regardless of retries. A missing scan or generation error produces
an unknown outcome. A clean rescan alone cannot establish task success.
The script never forwards guidance to the validator. It scans each actual
answer with `rulepack lint --json --files answer.py` and feeds back the
same distinct messages and independent test failure in both arms.

## Decision

**Keep guidance experimental.** On Windows, the final run reproduced the
first run's outcomes and token totals. The two paired runs use the same
seeds, so only the final eight pairs count. Calibration passed squares and
exhausted names. The earlier Qwen feasibility runs exhausted three of four
sessions. A manual Llama sentinel prompt returned the word ORCHID from
the note before any edit. An earlier numeric sentinel was copied incorrectly.

| Measure | Reactive | Static |
| --- | ---: | ---: |
| First scan failures | 0/8 | 0/8 |
| Sessions with a violation, all unresolved | 2/8 | 2/8 |
| Median corrective cycles | 2 | 2 |
| Independent and combined passes | 3/8 | 0/8 |
| Exhausted / unknown | 5 / 0 | 8 / 0 |
| Median seconds to independent pass among passes | 1.06 | unavailable |
| Median wall seconds, all tasks | 4.40 | 5.62 |
| Input / output tokens | 1107 / 148 | 2622 / 162 |
| Warm prompt assembly p50 / nearest-rank p95, ms | <0.01 / <0.01 | 49.2 / 56.2 |

Warm timings exclude the first lookup in each arm. The seven remaining
lookups make p95 the maximum. All three discordant pairs favored reactive (squares, seeds 1 through 3).
The exact two-sided sign test gives p = 0.25. Repeated seeds on only two
tasks cannot establish a general effect. No first scan failed, leaving
no room to improve that metric. Clean scans included incorrect answers.
Lookup met the latency target, but tokens rose 122% and retries did not
fall. Do not train a selector on these data or roll out a host integration.

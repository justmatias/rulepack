---
title: "Profile lint and hook latency"
description: "Measure CLI and agent hook latency locally with RULEPACK_TIMING_ENABLED and profile_latency.py."
---

Measure cold-cache, warm-cache, and hook latency locally using rulepack's timing harness.

**Assumes:** [Scanning and overrides](/learn/scanning-and-overrides/), [Agent hooks](/learn/agent-hooks/).

## 1. Run the latency harness

```bash
uv run --frozen python scripts/profile_latency.py
```

The harness runs two fixture rules against a disposable Git project and local locked Git source (1 warmup + 30 timed runs per workload) and prints JSON records with median and p95 latency in milliseconds.

## 2. Inspect phase timings on any command

Set `RULEPACK_TIMING_ENABLED=true` on any [`rulepack lint`](/reference/#rulepack-lint) or [`rulepack hook`](/reference/#agent-hooks) invocation to emit `rulepack timing <phase> <milliseconds>` lines to stderr covering config resolution, pack loading, merged ast-grep config construction, and the ast-grep subprocess call.

<details>
<summary>Aside: CI regression reporting on main</summary>

The latency workflow runs on pushes to `main` across Ubuntu, macOS, and Windows and retains JSONL artifacts. A regression is confirmed when two consecutive runs exceed the slowest baseline p95 (from at least 5 prior runs) by more than 20% and 100 ms, and is grouped into one open `"Latency regression on main"` issue.

</details>

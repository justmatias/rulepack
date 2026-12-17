---
title: "Lint and hook latency experiment"
---

Run `uv run --frozen python scripts/profile_latency.py` locally on Windows,
macOS, or Linux. The harness uses two fixture rules,
a disposable Git project and a local Git source pinned by `rulepack.lock`.
It reports OS, Python and ast-grep versions, followed by one JSON record per
workload with file and rule counts and median and nearest-rank p95 in milliseconds.

Each workload runs once without timings to obtain the expected output, once to
warm up, then 30 times with timings enabled. Each invocation starts a fresh
Python process, and bytecode writes are disabled in the CLI and its hook
child. The cold locked-pack case clears the isolated Rulepack cache
before every invocation, so it includes local Git fetch and extraction. OS
filesystem caches are left in their normal state. The warm locked-pack case
uses a populated cache. The same 20-file working-tree workload is used for
both so that the pack-cache effect can be compared directly. Hook measurements
exercise the actual post-edit subprocess path in a single project, passing
`--min-severity warning` so the warning fixture still emits diagnostics under
the default `error` threshold and remains comparable with earlier samples.

Set `RULEPACK_TIMING_ENABLED=true` on the CLI or hook to emit
`rulepack timing <phase> <milliseconds>` lines to stderr. Phases cover config
resolution, pack loading, construction of the merged ast-grep configuration,
and wall time inside the ast-grep subprocess call. The engine phase includes
native process startup and output capture. Use ast-grep's native `--inspect`
for rule discovery. Per-rule `--filter` runs change startup and parsing costs,
so their durations cannot be summed to estimate the full scan.

The harness subtracts the four phase durations from wall time for each sample
before summarizing unexplained time. That remainder includes Python startup,
parent hook dispatch and config resolution, file selection, staged snapshot materialization, reporting,
cleanup and measurement overhead. The phase percentiles describe separate
distributions and should not be added. Compare runs on the same machine.
Fixture results characterize these workloads and do not set a latency SLA.

Consider F19 only if a phase accounts for at least 25% of end-to-end p95
(measure the phase in the samples around wall-clock p95) and a targeted
experiment improves end-to-end p95 by at least 20% with identical findings.

The workflow runs on pushes to `main` and retains a JSONL artifact for each
successful Ubuntu, macOS, and Windows benchmark. The reporter uses the latest
available artifacts from the last ten main pushes, even when workflows finish
out of order. A platform is compared only when its latest measurement comes
from the workflow run that started the report or a later one. The job summary
lists each platform's latest measurement with its run and commit, and marks
the comparison as unavailable (no fresh measurement), insufficient (too little
comparable history) or evaluated. The log warns about every platform that was
not evaluated, so a failed benchmark never reads as a clean comparison.
The two latest runs for each platform
must contain the same workload and report the same OS, Python and ast-grep
versions. A workload can alert once it has five earlier measurements from that
environment. The second run confirms a regression when both measurements
exceed the slowest baseline p95 by more than 20% and 100 ms. Using the slowest
baseline accounts for some of the variation on shared runners.

The reporter groups confirmed regressions in one open issue, "Latency regression
on main". Each platform and workload gets a row with linked baseline, initial,
and confirmation measurements, plus the initial and confirmation commits.
Future runs update the issue in place while it stays open. The Actions job
summary lists timed phases that account for at least 25% of the wall-clock p95
sample in the fresh measurement for each platform. Those phases
appear as optimization candidates even when there are no confirmed regressions.

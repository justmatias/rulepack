# Lint and hook latency experiment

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
exercise the actual post-edit subprocess path in a single project.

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

The workflow runs on pushes to `main` on Ubuntu, macOS, and Windows. A macOS
profile failure does not block reporting for the other platforms. For each
platform, the publishing job compares the two latest of the last ten main
pushes that retain that platform's artifact with up to five earlier ones that
report the same OS, Python and ast-grep versions. A run whose report finishes
late therefore still sees newer runs. A workload
regresses when both latest runs are at least 20% and 100 ms slower at
wall-clock p95 than the slowest of those earlier runs. Comparing against the
slowest run keeps shared-runner noise, which reaches 50% between runs on
Windows, from reporting regressions without a code change. All regressions go
into one issue titled "Latency regression on main", which later runs update in
place while it stays open.

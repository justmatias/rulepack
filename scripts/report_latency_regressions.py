import json
import os
import subprocess
import sys
from operator import itemgetter
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal, TypedDict

PLATFORMS = ("ubuntu-latest", "macos-latest", "windows-latest")
HISTORY_LIMIT = 10
BASELINE_RUNS = 5
ISSUE_TITLE = "Latency regression on main"


class BenchmarkRun(TypedDict):
    number: int
    databaseId: int
    url: str
    headSha: str


class WorkloadTiming(TypedDict):
    p95: float
    tail_phases: dict[str, float]


class Measurement(TypedDict):
    run: BenchmarkRun
    environment: str
    results: dict[str, WorkloadTiming]


class Comparison(TypedDict):
    status: Literal["unavailable", "insufficient", "evaluated"]
    detail: str
    rows: list[str]


def run_github(*arguments: str) -> str:
    return subprocess.check_output(["gh", *arguments], encoding="utf-8")


def read_results(path: Path) -> tuple[str, dict[str, WorkloadTiming]]:
    environment, *lines = path.read_text(encoding="utf-8").splitlines()
    results = {}
    for line in lines:
        row = json.loads(line)
        workload = (
            f"{row['mode']}, {row['source']}, cache {row['cache']}, "
            f"{row['files']} files, {row['rules']} rules, {row['samples']} samples"
        )
        results[workload] = WorkloadTiming(
            p95=row["milliseconds"]["wall"]["p95"],
            tail_phases=row.get("wall_p95_sample_ms", {}),
        )
    return environment, results


def list_main_runs() -> list[BenchmarkRun]:
    history: list[BenchmarkRun] = json.loads(
        run_github(
            "run",
            "list",
            "--workflow",
            "profile-latency.yml",
            "--branch",
            "main",
            "--event",
            "push",
            "--limit",
            str(HISTORY_LIMIT),
            "--json",
            "number,databaseId,url,headSha",
        )
    )
    return history


def download_measurements(
    runs: list[BenchmarkRun], root: Path
) -> dict[str, list[Measurement]]:
    """Each platform's retained measurements, oldest run first."""
    measurements: dict[str, list[Measurement]] = {
        platform: [] for platform in PLATFORMS
    }
    for run in sorted(runs, key=itemgetter("number")):
        run_id = str(run["databaseId"])
        directory = root / run_id
        try:
            run_github(
                "run",
                "download",
                run_id,
                "--pattern",
                "latency-*",
                "-D",
                str(directory),
            )
        except subprocess.CalledProcessError:
            continue
        for platform in PLATFORMS:
            path = Path(directory, f"latency-{platform}", "latency.jsonl")
            if path.is_file():
                environment, results = read_results(path)
                measurements[platform].append(
                    Measurement(run=run, environment=environment, results=results)
                )
    return measurements


def compare_platform(
    *, platform: str, series: list[Measurement], current_run: int
) -> Comparison:
    """Regressions confirmed in the two latest retained runs, when they are fresh."""
    if not series or series[-1]["run"]["number"] < current_run:
        return Comparison(
            status="unavailable",
            detail=f"no measurement from run #{current_run} or later",
            rows=[],
        )
    if len(series) < 2:
        return Comparison(
            status="insufficient", detail="no earlier measurement", rows=[]
        )
    *earlier, previous, current = series
    if previous["environment"] != current["environment"]:
        return Comparison(
            status="insufficient",
            detail=f"environment changed since run #{previous['run']['number']}",
            rows=[],
        )
    return compare_workloads(
        platform=platform, earlier=earlier, previous=previous, current=current
    )


def compare_workloads(
    *,
    platform: str,
    earlier: list[Measurement],
    previous: Measurement,
    current: Measurement,
) -> Comparison:
    """Regressions in workloads that have a full baseline from the same environment."""
    comparable = [
        item for item in earlier if item["environment"] == current["environment"]
    ]
    compared = 0
    rows = []
    for workload, timing in current["results"].items():
        baseline = [
            (item["results"][workload]["p95"], item["run"]["url"])
            for item in comparable
            if workload in item["results"]
        ][-BASELINE_RUNS:]
        previous_timing = previous["results"].get(workload)
        if len(baseline) < BASELINE_RUNS or previous_timing is None:
            continue
        compared += 1
        slowest_baseline, baseline_url = max(baseline, key=itemgetter(0))
        previous_p95 = previous_timing["p95"]
        current_p95 = timing["p95"]
        if min(previous_p95, current_p95) <= slowest_baseline + max(
            100, slowest_baseline * 0.2
        ):
            continue
        rows.append(
            f"| {platform} | {workload} | {current['environment']} "
            f"| [{slowest_baseline:.2f} ms]({baseline_url}) "
            f"| [{previous_p95:.2f} ms]({previous['run']['url']}) "
            f"`{previous['run']['headSha']}` "
            f"| [{current_p95:.2f} ms]({current['run']['url']}) "
            f"`{current['run']['headSha']}` |"
        )
    if not compared:
        return Comparison(
            status="insufficient",
            detail=f"no workload has {BASELINE_RUNS} comparable baseline runs",
            rows=[],
        )
    return Comparison(
        status="evaluated",
        detail=f"compared {compared} of {len(current['results'])} workloads",
        rows=rows,
    )


def publish_regressions(rows: list[str]) -> None:
    body = (
        "Wall-clock p95 exceeded the baseline by more than 100 ms and 20% "
        "in the two latest retained runs for each platform. "
        f"The baseline is the slowest of {BASELINE_RUNS} comparable runs.\n\n"
        "| Platform | Workload | Environment | Baseline | Initial | Confirmation |\n"
        "| --- | --- | --- | --- | --- | --- |\n"
        + "\n".join(rows)
        + "\n\nThis issue is updated in place while it stays open. "
        "Close it once the regressions are fixed or accepted."
    )
    pages = json.loads(
        run_github(
            "api",
            "--paginate",
            "--slurp",
            "repos/{owner}/{repo}/issues?state=open&creator=github-actions%5Bbot%5D",
        )
    )
    existing = next(
        (
            issue
            for page in pages
            for issue in page
            if issue["title"] == ISSUE_TITLE and "pull_request" not in issue
        ),
        None,
    )
    if existing is None:
        run_github("issue", "create", "--title", ISSUE_TITLE, "--body", body)
    elif existing["body"] != body:
        run_github("issue", "edit", str(existing["number"]), "--body", body)


def summarize_comparisons(
    *,
    measurements: dict[str, list[Measurement]],
    comparisons: dict[str, Comparison],
    current_run: int,
) -> str:
    rows = []
    for platform, comparison in comparisons.items():
        latest = "none"
        if series := measurements[platform]:
            run = series[-1]["run"]
            latest = f"[#{run['number']}]({run['url']}) `{run['headSha']}`"
        rows.append(
            f"| {platform} | {latest} | {comparison['status']} "
            f"| {comparison['detail']} |"
        )
    return (
        "## Latency comparison\n\n"
        f"Fresh measurements come from run #{current_run} or later.\n\n"
        "| Platform | Latest measurement | Status | Detail |\n"
        "| --- | --- | --- | --- |\n" + "\n".join(rows) + "\n\n"
    )


def summarize_candidates(latest_measurements: dict[str, Measurement]) -> str:
    rows = []
    for platform, latest in latest_measurements.items():
        for workload, timing in latest["results"].items():
            phases = timing["tail_phases"]
            wall = phases.get("wall", 0)
            if wall <= 0:
                continue
            for phase, duration in phases.items():
                if phase in {"wall", "unexplained"} or duration < wall * 0.25:
                    continue
                rows.append(
                    f"| [{platform}]({latest['run']['url']}) | {workload} "
                    f"| {phase} | {duration:.2f} ms | {duration / wall:.1%} |"
                )
    heading = "## Optimization candidates\n\n"
    if not latest_measurements:
        return heading + "No fresh measurement to inspect.\n"
    if not rows:
        return (
            heading
            + "No measured phase accounted for 25% of the wall-clock p95 sample.\n"
        )
    return (
        heading
        + "Measured phases accounting for at least 25% of the wall-clock p95 sample.\n\n"
        "| Platform | Workload | Phase | Duration | Share of wall time |\n"
        "| --- | --- | --- | --- | --- |\n" + "\n".join(rows) + "\n"
    )


def main() -> None:
    runs = list_main_runs()
    current_run = int(
        os.environ.get("GITHUB_RUN_NUMBER")
        or max((run["number"] for run in runs), default=0)
    )
    with TemporaryDirectory() as directory:
        measurements = download_measurements(runs, Path(directory))
    comparisons = {
        platform: compare_platform(
            platform=platform, series=series, current_run=current_run
        )
        for platform, series in measurements.items()
    }
    fresh_measurements = {
        platform: measurements[platform][-1]
        for platform, comparison in comparisons.items()
        if comparison["status"] != "unavailable"
    }
    summary = summarize_comparisons(
        measurements=measurements, comparisons=comparisons, current_run=current_run
    ) + summarize_candidates(fresh_measurements)
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary_path).open("a", encoding="utf-8") as output:
            output.write(summary)
    else:
        sys.stdout.write(summary)
    rows = [row for comparison in comparisons.values() for row in comparison["rows"]]
    evaluated = [
        platform
        for platform, comparison in comparisons.items()
        if comparison["status"] == "evaluated"
    ]
    not_compared = [
        f"{platform} ({comparison['status']})"
        for platform, comparison in comparisons.items()
        if comparison["status"] != "evaluated"
    ]
    if rows:
        publish_regressions(rows)
    elif evaluated:
        sys.stdout.write(
            f"No sustained latency regression on {', '.join(evaluated)}.\n"
        )
    if not_compared:
        sys.stdout.write(
            f"::warning::Latency not compared: {', '.join(not_compared)}\n"
        )


if __name__ == "__main__":
    main()

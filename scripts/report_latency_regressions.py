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

ComparisonStatus = Literal[
    "unavailable",
    "stale",
    "incomparable",
    "insufficient",
    "clean",
    "regression",
]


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


class DownloadResult(TypedDict):
    measurements: dict[str, list[Measurement]]
    failed_runs: list[BenchmarkRun]


class PlatformEvaluation(TypedDict):
    platform: str
    status: ComparisonStatus
    latest_run: BenchmarkRun | None
    evaluated_workloads: int
    total_workloads: int
    rows: list[str]
    detail: str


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


def download_measurements(runs: list[BenchmarkRun], root: Path) -> DownloadResult:
    """Each platform's retained measurements, oldest run first, plus failed downloads."""
    measurements: dict[str, list[Measurement]] = {
        platform: [] for platform in PLATFORMS
    }
    failed_runs: list[BenchmarkRun] = []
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
            failed_runs.append(run)
            continue
        for platform in PLATFORMS:
            path = Path(directory, f"latency-{platform}", "latency.jsonl")
            if path.is_file():
                environment, results = read_results(path)
                measurements[platform].append(
                    Measurement(run=run, environment=environment, results=results)
                )
    return DownloadResult(measurements=measurements, failed_runs=failed_runs)


def _is_fresh(
    *,
    latest_run: BenchmarkRun,
    target_run_id: int | None,
    target_sha: str | None,
    latest_known_number: int | None,
) -> bool:
    if target_run_id is not None:
        return latest_run["databaseId"] == target_run_id
    if target_sha:
        return latest_run["headSha"] == target_sha
    if latest_known_number is not None:
        return latest_run["number"] == latest_known_number
    return True


def _compare_workloads(
    *,
    platform: str,
    earlier: list[Measurement],
    previous: Measurement,
    current: Measurement,
) -> tuple[int, list[str]]:
    comparable = [
        item for item in earlier if item["environment"] == current["environment"]
    ]
    evaluated = 0
    rows: list[str] = []
    for workload, timing in current["results"].items():
        baseline = [
            (item["results"][workload]["p95"], item["run"]["url"])
            for item in comparable
            if workload in item["results"]
        ][-BASELINE_RUNS:]
        previous_timing = previous["results"].get(workload)
        if len(baseline) < BASELINE_RUNS or previous_timing is None:
            continue
        evaluated += 1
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
    return evaluated, rows


def _empty_evaluation(
    *,
    platform: str,
    status: ComparisonStatus,
    latest_run: BenchmarkRun | None,
    detail: str,
    total_workloads: int = 0,
) -> PlatformEvaluation:
    return PlatformEvaluation(
        platform=platform,
        status=status,
        latest_run=latest_run,
        evaluated_workloads=0,
        total_workloads=total_workloads,
        rows=[],
        detail=detail,
    )


def evaluate_platform(
    *,
    platform: str,
    series: list[Measurement],
    target_run_id: int | None = None,
    target_sha: str | None = None,
    latest_known_number: int | None = None,
) -> PlatformEvaluation:
    """Classify one platform's evidence and compute fresh regression rows."""
    if not series:
        return _empty_evaluation(
            platform=platform,
            status="unavailable",
            latest_run=None,
            detail="no measurements available",
        )
    current = series[-1]
    latest_run = current["run"]
    total = len(current["results"])
    if not _is_fresh(
        latest_run=latest_run,
        target_run_id=target_run_id,
        target_sha=target_sha,
        latest_known_number=latest_known_number,
    ):
        return _empty_evaluation(
            platform=platform,
            status="stale",
            latest_run=latest_run,
            total_workloads=total,
            detail=(
                f"latest measurement is stale (run #{latest_run['number']} "
                f"`{latest_run['headSha'][:7]}`)"
            ),
        )
    if len(series) < 2:
        return _empty_evaluation(
            platform=platform,
            status="insufficient",
            latest_run=latest_run,
            total_workloads=total,
            detail=f"need {BASELINE_RUNS + 2} comparable runs, have {len(series)}",
        )
    *earlier, previous, current = series
    if previous["environment"] != current["environment"]:
        return _empty_evaluation(
            platform=platform,
            status="incomparable",
            latest_run=latest_run,
            total_workloads=total,
            detail="environment changed between the two latest runs",
        )
    evaluated, rows = _compare_workloads(
        platform=platform, earlier=earlier, previous=previous, current=current
    )
    if evaluated == 0:
        comparable_count = (
            sum(1 for item in earlier if item["environment"] == current["environment"])
            + 2
        )
        return _empty_evaluation(
            platform=platform,
            status="insufficient",
            latest_run=latest_run,
            total_workloads=total,
            detail=(
                f"need {BASELINE_RUNS + 2} comparable runs "
                f"({BASELINE_RUNS} baseline + 2 latest), have {comparable_count}"
            ),
        )
    status: ComparisonStatus = "regression" if rows else "clean"
    detail = (
        f"{len(rows)}/{evaluated} workloads regressed"
        if rows
        else f"{evaluated}/{total} workloads evaluated cleanly"
    )
    return PlatformEvaluation(
        platform=platform,
        status=status,
        latest_run=latest_run,
        evaluated_workloads=evaluated,
        total_workloads=total,
        rows=rows,
        detail=detail,
    )


def find_regressions(platform: str, series: list[Measurement]) -> list[str]:
    """Table rows for regressions confirmed in the two latest retained runs."""
    return evaluate_platform(platform=platform, series=series)["rows"]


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


def summarize_evidence(
    *,
    evaluations: list[PlatformEvaluation],
    target_sha: str | None,
    failed_runs: list[BenchmarkRun],
) -> str:
    heading = "## Latency comparison status\n\n"
    header = (
        f"Target revision: `{target_sha}`\n\n"
        if target_sha
        else "Target revision: latest workflow run\n\n"
    )
    table = (
        "| Platform | Status | Latest measurement | Details |\n"
        "| --- | --- | --- | --- |\n"
    )
    rows = []
    for item in evaluations:
        run = item["latest_run"]
        latest = (
            f"[#{run['number']}]({run['url']}) `{run['headSha'][:7]}`"
            if run is not None
            else "none"
        )
        rows.append(
            f"| {item['platform']} | {item['status']} | {latest} | {item['detail']} |"
        )
    note = ""
    if failed_runs:
        failed_links = ", ".join(
            f"[#{run['number']}]({run['url']})" for run in failed_runs
        )
        note = f"\nArtifact download failed for runs: {failed_links}.\n"
    return heading + header + table + "\n".join(rows) + "\n" + note + "\n"


def summarize_candidates(measurements: dict[str, list[Measurement]]) -> str:
    rows = []
    has_measurements = False
    for platform, series in measurements.items():
        if not series:
            continue
        has_measurements = True
        latest = series[-1]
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
    if not has_measurements:
        return heading + "No latency measurements were available to inspect.\n"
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


def format_verdict(evaluations: list[PlatformEvaluation]) -> str:
    rows = [row for item in evaluations for row in item["rows"]]
    if rows:
        return f"Confirmed {len(rows)} sustained latency regression(s).\n"
    clean = [item["platform"] for item in evaluations if item["status"] == "clean"]
    incomplete = [
        f"{item['platform']} ({item['status']})"
        for item in evaluations
        if item["status"] != "clean"
    ]
    if not clean:
        return (
            "No fresh latency comparison could be evaluated "
            f"({', '.join(incomplete)}).\n"
        )
    if incomplete:
        return (
            "No sustained latency regression in evaluated platforms "
            f"({', '.join(clean)}); missing or incomplete: {', '.join(incomplete)}.\n"
        )
    return "No sustained latency regression.\n"


def _parse_target_run_id() -> int | None:
    raw = os.environ.get("GITHUB_RUN_ID", "").strip()
    return int(raw) if raw.isdigit() else None


def main() -> None:
    runs = list_main_runs()
    target_run_id = _parse_target_run_id()
    latest_known = max(runs, key=itemgetter("number")) if runs else None
    target_sha = os.environ.get("GITHUB_SHA") or (
        latest_known["headSha"] if latest_known is not None else None
    )
    latest_known_number = latest_known["number"] if latest_known is not None else None

    with TemporaryDirectory() as directory:
        downloaded = download_measurements(runs, Path(directory))
    evaluations = [
        evaluate_platform(
            platform=platform,
            series=downloaded["measurements"][platform],
            target_run_id=target_run_id,
            target_sha=target_sha,
            latest_known_number=latest_known_number,
        )
        for platform in PLATFORMS
    ]
    summary = summarize_evidence(
        evaluations=evaluations,
        target_sha=target_sha,
        failed_runs=downloaded["failed_runs"],
    ) + summarize_candidates(downloaded["measurements"])
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with Path(summary_path).open("a", encoding="utf-8") as output:
            output.write(summary)
    else:
        sys.stdout.write(summary)
    rows = [row for item in evaluations for row in item["rows"]]
    if rows:
        publish_regressions(rows)
    sys.stdout.write(format_verdict(evaluations))


if __name__ == "__main__":
    main()

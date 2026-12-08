import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TypedDict

PLATFORMS = ("ubuntu-latest", "macos-latest", "windows-latest")
HISTORY_LIMIT = 10
BASELINE_RUNS = 5
ISSUE_TITLE = "Latency regression on main"


class BenchmarkRun(TypedDict):
    number: int
    databaseId: int
    url: str


class Measurement(TypedDict):
    run: BenchmarkRun
    environment: str
    results: dict[str, float]


def run_github(*arguments: str) -> str:
    return subprocess.check_output(["gh", *arguments], encoding="utf-8")


def read_results(path: Path) -> tuple[str, dict[str, float]]:
    environment, *lines = path.read_text(encoding="utf-8").splitlines()
    results = {}
    for line in lines:
        row = json.loads(line)
        workload = (
            f"{row['mode']}, {row['source']}, cache {row['cache']}, "
            f"{row['files']} files, {row['rules']} rules, {row['samples']} samples"
        )
        results[workload] = row["milliseconds"]["wall"]["p95"]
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
            "number,databaseId,url",
        )
    )
    return history


def download_measurements(runs: list[BenchmarkRun]) -> dict[str, list[Measurement]]:
    """Each platform's retained measurements, oldest run first."""
    measurements: dict[str, list[Measurement]] = {
        platform: [] for platform in PLATFORMS
    }
    for run in sorted(runs, key=lambda run: run["number"]):
        directory = str(run["databaseId"])
        try:
            run_github(
                "run", "download", directory, "--pattern", "latency-*", "-D", directory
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


def find_regressions(platform: str, series: list[Measurement]) -> list[str]:
    """Table rows for workloads slower in both latest runs than every baseline run."""
    *earlier, previous, current = series
    baseline = [
        item for item in earlier if item["environment"] == current["environment"]
    ][-BASELINE_RUNS:]
    if not baseline or previous["environment"] != current["environment"]:
        return []
    rows = []
    for workload, current_p95 in current["results"].items():
        slowest_baseline = max(item["results"].get(workload, 0) for item in baseline)
        previous_p95 = previous["results"].get(workload, 0)
        if min(previous_p95, current_p95) < slowest_baseline + max(
            100, slowest_baseline * 0.2
        ):
            continue
        rows.append(
            f"| {platform} | {workload} | {slowest_baseline:.2f} "
            f"| [{previous_p95:.2f}]({previous['run']['url']}) "
            f"| [{current_p95:.2f}]({current['run']['url']}) |"
        )
    return rows


def main() -> None:
    run_id = int(os.environ["GITHUB_RUN_ID"])
    repository_url = (
        f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
    )
    current = BenchmarkRun(
        number=int(os.environ["GITHUB_RUN_NUMBER"]),
        databaseId=run_id,
        url=f"{repository_url}/actions/runs/{run_id}",
    )
    history = [run for run in list_main_runs() if run["number"] < current["number"]]
    measurements = download_measurements([*history, current])
    rows = [
        row
        for platform, series in measurements.items()
        if len(series) >= 3 and series[-1]["run"] == current
        for row in find_regressions(platform, series)
    ]
    if not rows:
        sys.stdout.write("No sustained latency regression.\n")
        return
    body = (
        "Wall-clock p95 in the two latest main runs is at least 100 ms and 20% "
        f"slower than the slowest of the previous {BASELINE_RUNS} runs.\n\n"
        "| Platform | Workload | Slowest baseline ms | Previous ms | Current ms |\n"
        "| --- | --- | --- | --- | --- |\n" + "\n".join(rows) + "\n\n"
        f"Commit: `{os.environ['GITHUB_SHA']}`\n\n"
        "This issue is updated in place while it stays open. "
        "Close it once the regression is fixed or accepted."
    )
    open_issues = json.loads(
        run_github(
            "issue",
            "list",
            "--state",
            "open",
            "--limit",
            "1000",
            "--json",
            "number,title",
        )
    )
    existing = [
        issue["number"] for issue in open_issues if issue["title"] == ISSUE_TITLE
    ]
    if existing:
        run_github("issue", "edit", str(existing[0]), "--body", body)
    else:
        run_github("issue", "create", "--title", ISSUE_TITLE, "--body", body)


if __name__ == "__main__":
    main()

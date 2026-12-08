import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TypedDict

PLATFORMS = ("ubuntu-latest", "macos-latest", "windows-latest")
HISTORY_LIMIT = 10


class BenchmarkRun(TypedDict):
    number: int
    databaseId: int
    url: str
    headSha: str
    conclusion: str
    status: str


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
            "number,databaseId,url,headSha,conclusion,status",
        )
    )
    return history


def find_comparisons(
    current: BenchmarkRun,
) -> dict[str, list[tuple[BenchmarkRun, BenchmarkRun, BenchmarkRun]]]:
    history = list_main_runs()
    if len(history) == HISTORY_LIMIT and current["number"] < min(
        run["number"] for run in history
    ):
        return {platform: [] for platform in PLATFORMS}
    runs = sorted(
        [current, *(run for run in history if run["number"] != current["number"])],
        key=lambda run: run["number"],
    )
    candidates = [
        group
        for group in zip(runs, runs[1:], runs[2:], strict=False)
        if (current in group or any(run["conclusion"] == "cancelled" for run in group))
        and all(run == current or run["status"] == "completed" for run in group)
    ]
    repository = os.environ["GITHUB_REPOSITORY"]
    required = {f"latency-{platform}" for platform in PLATFORMS}
    available: dict[int, set[str]] = {}
    for run_id in dict.fromkeys(
        run["databaseId"] for group in candidates for run in group
    ):
        artifacts = json.loads(
            run_github("api", f"repos/{repository}/actions/runs/{run_id}/artifacts")
        )["artifacts"]
        available[run_id] = required & {
            artifact["name"] for artifact in artifacts if not artifact["expired"]
        }
    return {
        platform: [
            group
            for group in candidates
            if all(
                f"latency-{platform}" in available[run["databaseId"]] for run in group
            )
        ]
        for platform in PLATFORMS
    }


def main() -> None:
    run_id = int(os.environ["GITHUB_RUN_ID"])
    repository_url = (
        f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
    )
    current = BenchmarkRun(
        number=int(os.environ["GITHUB_RUN_NUMBER"]),
        databaseId=run_id,
        url=f"{repository_url}/actions/runs/{run_id}",
        headSha=os.environ["GITHUB_SHA"],
        conclusion="",
        status="in_progress",
    )
    comparisons = find_comparisons(current)
    if not any(comparisons.values()):
        sys.stdout.write("No complete comparison with retained main artifacts.\n")
        return
    for run_id in dict.fromkeys(
        run["databaseId"]
        for groups in comparisons.values()
        for group in groups
        for run in group
    ):
        directory = str(run_id)
        run_github(
            "run", "download", directory, "--pattern", "latency-*", "-D", directory
        )

    issue_titles = {
        issue["title"]
        for issue in json.loads(
            run_github(
                "issue", "list", "--state", "open", "--limit", "1000", "--json", "title"
            )
        )
    }
    for platform, platform_comparisons in comparisons.items():
        for comparison in platform_comparisons:
            report_platform(
                platform=platform,
                runs=comparison,
                issue_titles=issue_titles,
            )


def report_platform(
    *,
    platform: str,
    runs: tuple[BenchmarkRun, BenchmarkRun, BenchmarkRun],
    issue_titles: set[str],
) -> None:
    baseline, preceding, latest = runs
    measurements = [
        read_results(
            Path(str(run["databaseId"]), f"latency-{platform}", "latency.jsonl")
        )
        for run in runs
    ]
    if len({item[0] for item in measurements}) != 1:
        return
    original, previous, current = (item[1] for item in measurements)
    for workload, baseline_p95 in original.items():
        previous_p95 = previous.get(workload, 0)
        current_p95 = current.get(workload, 0)
        title = f"Latency regression on {platform} ({workload})"
        if (
            min(previous_p95, current_p95) < baseline_p95 + max(100, baseline_p95 * 0.2)
            or title in issue_titles
        ):
            continue
        run_github(
            "issue",
            "create",
            "--title",
            title,
            "--body",
            (
                f"Wall-clock p95 increased by at least 100 ms and 20% in two runs.\n\n"
                f"- Baseline {baseline_p95:.2f} ms ([run]({baseline['url']}))\n"
                f"- Previous {previous_p95:.2f} ms ([run]({preceding['url']}))\n"
                f"- Current {current_p95:.2f} ms ([run]({latest['url']}))\n\n"
                f"Commit: `{latest['headSha']}`\n\n"
                f"Environment: {measurements[0][0]}"
            ),
        )
        issue_titles.add(title)


if __name__ == "__main__":
    main()

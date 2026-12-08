import json
import os
import subprocess
import sys
from pathlib import Path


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


def main() -> None:
    current_run = os.environ["GITHUB_RUN_ID"]
    run_number = int(os.environ["GITHUB_RUN_NUMBER"])
    history = json.loads(
        run_github(
            "run",
            "list",
            "--workflow",
            "profile-latency.yml",
            "--branch",
            "main",
            "--event",
            "push",
            "--status",
            "success",
            "--limit",
            "10",
            "--json",
            "number,databaseId,url",
        )
    )
    earlier = sorted(
        (run for run in history if run["number"] < run_number),
        key=lambda run: run["number"],
        reverse=True,
    )
    if len(earlier) < 2:
        sys.stdout.write(
            "Collecting two successful main runs before reporting regressions.\n"
        )
        return

    preceding, baseline = earlier[:2]
    for run_id, directory in (
        (current_run, "current"),
        (str(preceding["databaseId"]), "preceding"),
        (str(baseline["databaseId"]), "baseline"),
    ):
        run_github("run", "download", run_id, "--pattern", "latency-*", "-D", directory)

    issue_titles = {
        issue["title"]
        for issue in json.loads(
            run_github(
                "issue", "list", "--state", "open", "--limit", "1000", "--json", "title"
            )
        )
    }
    current_url = (
        f"{os.environ['GITHUB_SERVER_URL']}/{os.environ['GITHUB_REPOSITORY']}"
        f"/actions/runs/{current_run}"
    )
    run_urls = {
        "current": current_url,
        "preceding": preceding["url"],
        "baseline": baseline["url"],
    }
    for platform in ("ubuntu-latest", "windows-latest"):
        report_platform(platform=platform, run_urls=run_urls, issue_titles=issue_titles)


def report_platform(
    *, platform: str, run_urls: dict[str, str], issue_titles: set[str]
) -> None:
    filename = Path(f"latency-{platform}") / "latency.jsonl"
    environment, current = read_results(Path("current") / filename)
    preceding_environment, previous = read_results(Path("preceding") / filename)
    baseline_environment, original = read_results(Path("baseline") / filename)
    if environment != preceding_environment or environment != baseline_environment:
        return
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
                f"- Baseline {baseline_p95:.2f} ms ([run]({run_urls['baseline']}))\n"
                f"- Previous {previous_p95:.2f} ms ([run]({run_urls['preceding']}))\n"
                f"- Current {current_p95:.2f} ms ([run]({run_urls['current']}))\n\n"
                f"Commit: `{os.environ['GITHUB_SHA']}`\n\n"
                f"Environment: {environment}"
            ),
        )


if __name__ == "__main__":
    main()

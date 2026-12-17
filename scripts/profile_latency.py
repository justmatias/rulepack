import json
import math
import os
import platform
import shutil
import statistics
import subprocess
import sys
import tempfile
from contextlib import nullcontext
from operator import itemgetter
from pathlib import Path
from time import perf_counter

from rulepack.engine import find_tool
from rulepack.utils import TIMING_PREFIX

SAMPLES = 30
CLI = [sys.executable, "-B", "-m", "rulepack"]
RULES = Path(__file__).resolve().parents[1] / "tests/fixtures/lint/rules"


def git(root: Path, *arguments: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(root), *arguments], text=True
    ).strip()


def commit_fixture(root: Path) -> None:
    git(root, "init", "-q")
    git(root, "config", "core.autocrlf", "false")
    git(root, "add", ".")
    git(
        root,
        "-c",
        "user.name=Benchmark",
        "-c",
        "user.email=bench@example.org",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-qm",
        "Fixture",
    )


def create_workspace(*, root: Path, count: int, locked: bool) -> None:
    root.mkdir()
    settings = ""
    if locked:
        source = root.with_name("source")
        source.mkdir()
        shutil.copytree(RULES, source / "lint/rules")
        (source / "packs.toml").write_text(
            '[packs.sample]\nchecks = ["sample-warning", "sample-error"]\n',
            encoding="utf-8",
        )
        commit_fixture(source)
        settings = (
            'packs = ["fixture/sample"]\n[sources.fixture]\n'
            f'git = "{source.as_uri()}"\nref = "HEAD"\n'
        )
    else:
        shutil.copytree(RULES, root / "lint/rules")
    (root / ".rulepack.toml").write_text(settings, encoding="utf-8")
    if locked:
        subprocess.run(
            [*CLI, "packs", "lock"], cwd=root, check=True, capture_output=True
        )
    commit_fixture(root)
    for index in range(count):
        (root / f"sample_{index}.py").write_text("print(1)\n", encoding="utf-8")
    git(root, "add", ".")


def read_result(
    *, completed: subprocess.CompletedProcess[str], mode: str, count: int
) -> tuple[tuple[int, str, list[str]], dict[str, float]]:
    diagnostics = []
    phases = {}
    for line in completed.stderr.splitlines():
        if line.startswith(TIMING_PREFIX):
            phase, milliseconds = line.removeprefix(TIMING_PREFIX).split()
            phases[phase] = float(milliseconds)
        else:
            diagnostics.append(line)
    normalized_output = completed.stdout
    if mode == "hook":
        omitted = 0
        shown = diagnostics
        if diagnostics and diagnostics[-1].startswith("... "):
            shown = diagnostics[:-1]
            expected_omitted = count - len(shown)
            if diagnostics[-1].startswith(
                f"... {expected_omitted} more findings omitted."
            ):
                omitted = expected_omitted
        valid = (
            completed.returncode == 2
            and not completed.stdout
            and bool(shown)
            and len(shown) + omitted == count
            and all(" sample-warning:" in line for line in shown)
        )
    else:
        report = json.loads(completed.stdout)
        findings = report["scan"]["findings"]
        findings.sort(key=itemgetter("file"))
        normalized_output = json.dumps(report)
        valid = (
            completed.returncode == 1
            and len(findings) == count
            and all(finding["rule"] == "sample-warning" for finding in findings)
        )
    if not valid:
        raise ValueError(f"Unexpected result for {mode}: {completed}")
    return (completed.returncode, normalized_output, diagnostics), phases


def build_invocation(
    *, root: Path, count: int, mode: str
) -> tuple[list[str], str | None]:
    lint = [*CLI, "lint", "--json"]
    if mode == "staged":
        return [*lint, "--changed", "--staged"], None
    paths = [f"sample_{index}.py" for index in range(count)]
    if mode != "hook":
        return [*lint, "--files", *paths], None
    patch = "\n".join(f"*** Update File: {path}" for path in paths)
    payload = json.dumps({
        "cwd": str(root),
        "tool_name": "apply_patch",
        "tool_input": {"command": patch},
    })
    return [*CLI, "hook", "post-edit", "--min-severity", "warning"], payload


def measure_invocation(
    *,
    command: list[str],
    root: Path,
    payload: str | None,
    timed: bool,
    cold: bool,
) -> tuple[subprocess.CompletedProcess[str], float]:
    environment = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if timed:
        environment["RULEPACK_TIMING_ENABLED"] = "true"
    else:
        environment.pop("RULEPACK_TIMING_ENABLED", None)
    with tempfile.TemporaryDirectory() if cold else nullcontext() as directory:
        if directory is not None:
            environment = {**environment, "XDG_CACHE_HOME": directory}
        started = perf_counter()
        completed = subprocess.run(
            command,
            cwd=root,
            input=payload,
            text=True,
            capture_output=True,
            encoding="utf-8",
            env=environment,
            check=False,
        )
        return completed, (perf_counter() - started) * 1000


def measure_case(
    *, root: Path, count: int, mode: str, cold: bool
) -> dict[str, list[float]]:
    command, payload = build_invocation(root=root, count=count, mode=mode)
    samples: dict[str, list[float]] = {}
    baseline = None
    for index in range(-2, SAMPLES):
        completed, total = measure_invocation(
            command=command,
            root=root,
            payload=payload,
            timed=index != -2,
            cold=cold,
        )
        outcome, phases = read_result(completed=completed, mode=mode, count=count)
        if index == -2:
            baseline = outcome
            if phases:
                raise ValueError("Timing output appeared with instrumentation disabled")
            continue
        if outcome != baseline or phases.keys() != {
            "config",
            "packs",
            "merged_config",
            "engine",
        }:
            raise ValueError(
                f"Instrumentation changed the result or missed a phase: {completed}"
            )
        if index >= 0:
            for phase, duration in {
                "wall": total,
                **phases,
                "unexplained": total - sum(phases.values()),
            }.items():
                samples.setdefault(phase, []).append(duration)
    return samples


def main() -> None:
    engine = subprocess.check_output([find_tool("ast-grep"), "--version"], text=True)
    sys.stdout.write(
        f"{platform.platform()}, Python {platform.python_version()}, {engine.strip()}\n"
    )
    sys.stdout.flush()
    with tempfile.TemporaryDirectory(prefix="rp-bench-") as directory:
        root = Path(directory)
        os.environ["XDG_CACHE_HOME"] = str(root / "cache")
        os.environ["HOME"] = os.environ["USERPROFILE"] = directory
        cases = [
            (False, 1, "working", False),
            (False, 20, "staged", False),
            (False, 1, "hook", False),
            (True, 20, "working", False),
            (True, 20, "working", True),
            (True, 1, "staged", False),
            (True, 20, "hook", False),
        ]
        for index, (locked, count, mode, cold) in enumerate(cases):
            case = root / str(index)
            case.mkdir()
            workspace = case / "project"
            create_workspace(root=workspace, count=count, locked=locked)
            if mode == "staged":
                for path in workspace.glob("sample_*.py"):
                    path.write_text("pass\n", encoding="utf-8")
            samples = measure_case(root=workspace, count=count, mode=mode, cold=cold)
            report_case(
                samples=samples, count=count, mode=mode, locked=locked, cold=cold
            )


def report_case(
    *, samples: dict[str, list[float]], count: int, mode: str, locked: bool, cold: bool
) -> None:
    percentile = math.ceil(0.95 * SAMPLES) - 1
    tail_index = sorted(range(SAMPLES), key=samples["wall"].__getitem__)[percentile]
    sys.stdout.write(
        json.dumps({
            "mode": mode,
            "source": "locked" if locked else "local",
            "cache": "cold" if cold else "warm" if locked else "unused",
            "files": count,
            "rules": 2,
            "samples": SAMPLES,
            "wall_p95_sample_ms": {
                phase: round(values[tail_index], 2) for phase, values in samples.items()
            },
            "milliseconds": {
                phase: {
                    "median": round(statistics.median(values), 2),
                    "p95": round(sorted(values)[percentile], 2),
                }
                for phase, values in samples.items()
            },
        })
        + "\n"
    )
    sys.stdout.flush()


if __name__ == "__main__":
    main()

import importlib.util
import json
from pathlib import Path
from types import ModuleType

_SCRIPT_PATH = (
    Path(__file__).resolve().parents[2] / "scripts" / "report_latency_regressions.py"
)


def load_reporter() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "report_latency_regressions", _SCRIPT_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_run(number: int, *, sha: str | None = None) -> dict[str, object]:
    return {
        "number": number,
        "databaseId": 1000 + number,
        "url": f"https://example.invalid/runs/{1000 + number}",
        "headSha": sha or f"{number:040x}",
    }


def make_measurement(
    *,
    number: int,
    p95: float,
    environment: str = "Linux-6.8, Python 3.12.0, ast-grep 0.30.0",
    sha: str | None = None,
) -> dict[str, object]:
    return {
        "run": make_run(number, sha=sha),
        "environment": environment,
        "results": {
            "working, local, cache warm, 1 files, 2 rules, 30 samples": {
                "p95": p95,
                "tail_phases": {"wall": p95, "engine": p95 * 0.5},
            }
        },
    }


def write_artifact(
    *,
    directory: Path,
    platform: str,
    p95: float,
    environment: str = "Linux-6.8, Python 3.12.0, ast-grep 0.30.0",
) -> None:
    folder = directory / f"latency-{platform}"
    folder.mkdir(parents=True, exist_ok=True)
    record = {
        "mode": "working",
        "source": "local",
        "cache": "warm",
        "files": 1,
        "rules": 2,
        "samples": 30,
        "milliseconds": {"wall": {"p95": p95}},
        "wall_p95_sample_ms": {"wall": p95, "engine": p95 * 0.5},
    }
    (folder / "latency.jsonl").write_text(
        f"{environment}\n{json.dumps(record)}\n", encoding="utf-8"
    )

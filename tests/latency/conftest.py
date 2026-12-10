import json
from collections.abc import Callable
from pathlib import Path

import pytest

from scripts import report_latency_regressions


@pytest.fixture
def github_issue_bodies() -> list[str]:
    return []


@pytest.fixture(
    params=[
        (200, 200, None, 200, 200, 350, 350),
        (200, 200, 200, 200, 200, 300, 350),
        (800, 800, 800, 800, 800, 1000, 950),
        (200, 200, 200, 200, 200, 350, 210),
        (200, 200, 200, 200, 200, None, 350),
    ],
    ids=[
        "incomplete-baseline",
        "absolute-threshold",
        "relative-threshold",
        "no-confirmation",
        "missing-previous-workload",
    ],
)
def unconfirmed_latency_history(
    request: pytest.FixtureRequest,
) -> tuple[int | None, ...]:
    return request.param


@pytest.fixture
def _route_job_summary(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(tmp_path / "summary.md"))


@pytest.fixture
def install_github_mock(
    monkeypatch: pytest.MonkeyPatch, github_issue_bodies: list[str]
) -> Callable[[tuple[int | None, ...], str], None]:
    def install(
        latency_history: tuple[int | None, ...], latest_environment: str
    ) -> None:
        def run_github(*arguments: str) -> str:
            match arguments[:2]:
                case ("run", "list"):
                    return json.dumps([
                        {
                            "number": number,
                            "databaseId": number,
                            "url": f"https://example.com/runs/{number}",
                            "headSha": f"commit-{number}",
                        }
                        for number in range(1, len(latency_history) + 1)
                    ])
                case ("run", "download"):
                    number = int(arguments[2])
                    environment = (
                        latest_environment
                        if number == len(latency_history)
                        else "original"
                    )
                    wall = latency_history[number - 1]
                    row = {
                        "mode": "working",
                        "source": "local",
                        "cache": "unused",
                        "files": 1,
                        "rules": 2,
                        "samples": 30,
                        "milliseconds": {"wall": {"p95": wall}},
                        "wall_p95_sample_ms": {
                            "wall": wall,
                            "engine": 100,
                            "config": 10,
                            "unexplained": 200,
                        },
                    }
                    lines = "" if wall is None else f"{json.dumps(row)}\n"
                    for platform in ("ubuntu-latest", "windows-latest"):
                        path = Path(
                            arguments[-1], f"latency-{platform}", "latency.jsonl"
                        )
                        path.parent.mkdir(parents=True)
                        path.write_text(f"{environment}\n{lines}", encoding="utf-8")
                case ("issue", "create"):
                    github_issue_bodies.append(arguments[-1])
                case ("issue", "edit"):
                    github_issue_bodies[0] = arguments[-1]
                case ("api", "--paginate"):
                    return json.dumps([
                        [
                            {
                                "number": 42,
                                "title": "Latency regression on main",
                                "body": body,
                            }
                            for body in github_issue_bodies
                        ]
                    ])
                case _:
                    raise AssertionError(f"Unexpected GitHub request {arguments}")
            return ""

        monkeypatch.setattr(report_latency_regressions, "run_github", run_github)

    return install


@pytest.fixture
def _mock_confirmed_regression(
    install_github_mock: Callable[[tuple[int | None, ...], str], None],
) -> None:
    install_github_mock((200, 200, 200, 200, 200, 350, 350), "original")

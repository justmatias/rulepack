import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.engine import AstGrepScan


@pytest.fixture(
    params=[
        ('{"ruleId":"no-print"}', "range"),
        ('{"range":{"start":{"line":0,"column":0}}}', "range.end"),
        (
            '{"range":{"start":{"line":0,"column":0},"end":{"line":0}}}',
            "range.end.column",
        ),
    ],
    ids=["range", "end", "end-column"],
)
def stream_match_missing_a_field(
    request: pytest.FixtureRequest,
) -> tuple[subprocess.CompletedProcess[str], str]:
    """A scan whose one stream match lacks a field, and that field's path."""
    line, missing_field = request.param
    completed = subprocess.CompletedProcess(["ast-grep"], 0, line + "\n", "")
    return completed, missing_field


@pytest.fixture(
    params=[
        "sg: malformed",
        "sg: entity|file|app.py: appliedRuleCount=unknown",
        "sg: entity|file|app.py: language=Python,ruleCount=1",
        "",
    ],
    ids=["malformed", "unreadable-count", "no-count", "matches-without-files"],
)
def incomplete_trace(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[
        (
            (
                "sg: entity|rule|no-print: finalSeverity=Error\n"
                "sg: entity|file|a.py: language=Python,appliedRuleCount=1,parseTime=3ms\n"
                "sg: entity|file|b.js: language=JavaScript,appliedRuleCount=0\n"
                "sg: entity|file|c.html: language=Html,appliedRuleCount=0\n"
                "sg: entity|file|c.html: language=JavaScript,appliedRuleCount=1\n"
                "sg: summary|file: scannedFileCount=3,skippedFileCount=0\n"
            ),
            {Path("a.py"), Path("c.html")},
        ),
        ("sg: entity|file|a.py: language=Python,appliedRuleCount=1\n", None),
        ("", None),
    ],
    ids=["traced", "no-summary", "no-trace"],
)
def inspection_trace_case(
    request: pytest.FixtureRequest,
) -> tuple[str, set[Path] | None]:
    """A scan's trace and the applicable files it names, None when it cannot say."""
    return request.param


@pytest.fixture
def long_file_selection() -> list[str]:
    return ["a" * 10_000, "b" * 10_000, "c" * 10_000]


@pytest.fixture
def stream_match_json() -> Callable[[str], str]:
    def build(rule: str) -> str:
        return (
            f'{{"file": "a.py", "ruleId": "{rule}", "severity": "error", '
            '"message": "msg", "range": {"start": {"line": 0, "column": 0}, '
            '"end": {"line": 0, "column": 1}}}\n'
        )

    return build


@pytest.fixture
def patch_batched_run(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[..., list[list[str]]]:
    def patch(
        *responses: subprocess.CompletedProcess[str],
    ) -> list[list[str]]:
        seen_batches: list[list[str]] = []
        iterator = iter(responses)

        def fake_run_tool(
            *, command: list[str], root: Path
        ) -> subprocess.CompletedProcess[str]:
            del root
            seen_batches.append(command[command.index("--") + 1 :])
            return next(iterator)

        monkeypatch.setattr("rulepack.engine.scan.run_tool", fake_run_tool)
        return seen_batches

    return patch


@pytest.fixture
def batched_scan(tmp_path: Path, long_file_selection: list[str]) -> AstGrepScan:
    return AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=long_file_selection
    )


@pytest.fixture(params=["warnings", "findings"])
def surviving_batch(
    request: pytest.FixtureRequest, stream_match_json: Callable[[str], str]
) -> subprocess.CompletedProcess[str]:
    """A batch that succeeds, with warnings on stderr or findings on stdout."""
    if request.param == "warnings":
        return subprocess.CompletedProcess(["ast-grep"], 0, "", "warning: slow\n")
    return subprocess.CompletedProcess(["ast-grep"], 1, stream_match_json("a"), "")


@pytest.fixture(params=[True, False], ids=["killed-first", "killed-last"])
def _patch_run_with_killed_batch(
    *,
    request: pytest.FixtureRequest,
    patch_batched_run: Callable[..., list[list[str]]],
    surviving_batch: subprocess.CompletedProcess[str],
) -> None:
    killed = subprocess.CompletedProcess(["ast-grep"], -9, "", "")
    batches = [killed, surviving_batch]
    if not request.param:
        batches.reverse()
    patch_batched_run(*batches)


@pytest.fixture
def patch_inspection_run(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[subprocess.CompletedProcess[str]], None]:
    def patch(response: subprocess.CompletedProcess[str]) -> None:
        monkeypatch.setattr("rulepack.engine.inspection.run_tool", lambda **_: response)

    return patch


@pytest.fixture
def inspection_root(tmp_path: Path) -> Path:
    """A project whose JavaScript rule also reaches HTML and globbed .mdc files."""
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / "no-debugger.yml").write_text(
        "id: no-debugger\nlanguage: JavaScript\nseverity: error\n"
        "rule: {pattern: debugger}\n",
        encoding="utf-8",
    )
    (tmp_path / "sgconfig.yml").write_text(
        'ruleDirs: [rules]\nlanguageGlobs: {javascript: ["*.mdc"]}\n',
        encoding="utf-8",
    )
    for name, text in {
        "app.js": "debugger\n",
        "notes.md": "# notes\n",
        "page.html": "<script>debugger</script>\n",
        "rule.mdc": "debugger\n",
    }.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


@pytest.fixture
def inspection_files(inspection_root: Path) -> list[Path]:
    return [
        inspection_root / name
        for name in ("app.js", "notes.md", "page.html", "rule.mdc")
    ]


@pytest.fixture
def _unset_path(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PATH", raising=False)


@pytest.fixture
def print_path_command() -> list[str]:
    """A child process that prints the PATH it was started with."""
    return [sys.executable, "-c", "import os; print(os.environ['PATH'])"]

import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest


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
        "",
    ]
)
def incomplete_trace(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[
        (
            (
                "sg: entity|file|a.py: language=Python,appliedRuleCount=1\n"
                "sg: entity|file|b.js: language=JavaScript,appliedRuleCount=0\n"
                "sg: summary|file: scannedFileCount=2,skippedFileCount=0\n"
            ),
            {Path("a.py")},
        ),
        ("", None),
    ],
    ids=["traced", "no-trace"],
)
def inspection_trace_case(
    request: pytest.FixtureRequest,
) -> tuple[str, set[Path] | None]:
    """A scan's trace and the applicable files it names, None when it names none."""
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

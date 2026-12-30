import contextlib
import json
import subprocess
import sys
from collections.abc import Callable, Generator
from pathlib import Path

import pytest

from rulepack.adapters.engine import INVALID_STREAM_MESSAGE, AstGrepScan, Sgconfig
from rulepack.adapters.runtime import measure_phase
from rulepack.core.models.lint import (
    FileListTarget,
    FullRootTarget,
    JsonScanFindings,
    ScanTarget,
)
from rulepack.core.packs import load_pack_checks
from rulepack.core.ports import (
    PackDeps,
    PreparedScanner,
    RuleEngine,
    SourceCatalogStore,
)
from rulepack.core.rules import open_lint_scanner
from rulepack.core.verify import check_source_packs
from tests.helpers.integration import PROJECT_STORE, SAMPLE_ERROR, symlink_or_skip


@pytest.fixture
def invalid_rule_path(tmp_path: Path) -> Path:
    return tmp_path / "lint" / "rules" / "invalid.yml"


@pytest.fixture
def _write_invalid_rule(
    invalid_rule_path: Path, request: pytest.FixtureRequest
) -> None:
    invalid_rule_path.parent.mkdir(parents=True)
    invalid_rule_path.write_text(request.param, encoding="utf-8")


@pytest.fixture
def _write_non_utf8_rule(invalid_rule_path: Path) -> None:
    invalid_rule_path.parent.mkdir(parents=True)
    invalid_rule_path.write_bytes(b"id: caf\xe9\n")


@pytest.fixture(params=["project", "pack", "pack-test", "user"])
def read_rules(
    *,
    request: pytest.FixtureRequest,
    tmp_path: Path,
    invalid_rule_path: Path,
    rule_engine: RuleEngine,
    catalog_store: SourceCatalogStore,
) -> Callable[[], object]:
    rules = invalid_rule_path.parent

    def check_pack_tests() -> object:
        (tmp_path / "packs.toml").touch()
        (rules.parent / "sgconfig.yml").write_text(
            "ruleDirs: []\ntestConfigs: [{testDir: rules}]\n", encoding="utf-8"
        )
        return check_source_packs(
            root=tmp_path, catalogs=catalog_store, engine=rule_engine
        )

    readers = {
        "project": lambda: list(
            Sgconfig(rule_directories=[rules]).iter_rule_documents()
        ),
        "pack": lambda: rule_engine.discover_source_checks(root=tmp_path),
        "pack-test": check_pack_tests,
        "user": lambda: rule_engine.read_user_checks(rules),
    }
    return readers[request.param]


@pytest.fixture
def _nest_rule_test_folders(source_work: Path) -> None:
    checks = source_work / "lint"
    nested = checks / "rule-tests" / "nested"
    nested.mkdir()
    (checks / "rule-tests" / "sample-error-test.yml").rename(
        nested / "sample-error-test.yml"
    )
    (checks / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\ntestConfigs:\n"
        "  - testDir: rule-tests\n  - testDir: rule-tests/nested\n",
        encoding="utf-8",
    )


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


@pytest.fixture(
    params=[
        ("file", ..., "Field required"),
        ("range.end.column", ..., "Field required"),
        ("severity", "off", "Input should be 'error', 'warning', 'info' or 'hint'"),
    ],
    ids=lambda param: f"{param[0]}={param[1]!r}",
)
def invalid_stream_match(
    request: pytest.FixtureRequest, stream_match_json: Callable[[str], str]
) -> tuple[subprocess.CompletedProcess[str], str]:
    path, value, reason = request.param
    match = json.loads(stream_match_json("no-print"))
    *parents, field = path.split(".")
    target = match
    for parent in parents:
        target = target[parent]
    if value is ...:
        del target[field]
    else:
        target[field] = value
    completed = subprocess.CompletedProcess(["ast-grep"], 0, json.dumps(match), "")
    return completed, f"{path}: {reason}"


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

        monkeypatch.setattr(
            "rulepack.adapters.engine.ast_grep.scan.run_tool", fake_run_tool
        )
        return seen_batches

    return patch


@pytest.fixture
def batched_scan(tmp_path: Path, long_file_selection: list[str]) -> AstGrepScan:
    return AstGrepScan(
        root=tmp_path,
        sgconfig=tmp_path / "sgconfig.yml",
        target=FileListTarget(files=long_file_selection),
    )


@pytest.fixture
def single_file_scan(tmp_path: Path) -> AstGrepScan:
    return AstGrepScan(
        root=tmp_path,
        sgconfig=tmp_path / "sgconfig.yml",
        target=FileListTarget(files=["a.py"]),
    )


@pytest.fixture
def inspection_scan(
    inspection_root: Path,
) -> Callable[[ScanTarget], AstGrepScan]:
    def build(target: ScanTarget) -> AstGrepScan:
        return AstGrepScan(
            root=inspection_root,
            sgconfig=inspection_root / "sgconfig.yml",
            target=target,
        )

    return build


@pytest.fixture
def open_project_scanner(
    pack_deps: PackDeps,
    rule_engine: RuleEngine,
) -> Callable[..., contextlib.AbstractContextManager[PreparedScanner | None]]:
    @contextlib.contextmanager
    def open_scanner(
        project: Path, *, user_rules: Path | None = None
    ) -> Generator[PreparedScanner | None, None, None]:
        config = PROJECT_STORE.resolve_config(start=project)
        checks = load_pack_checks(config=config, deps=pack_deps)
        with open_lint_scanner(
            config=config,
            checks=checks,
            user_rules=user_rules,
            engine=rule_engine,
            observe_phase=measure_phase,
        ) as (scanner, _):
            yield scanner

    return open_scanner


@pytest.fixture
def scan_rules(
    open_project_scanner: Callable[
        ..., contextlib.AbstractContextManager[PreparedScanner | None]
    ],
) -> Callable[[Path], set[str]]:
    def scan(project: Path) -> set[str]:
        with open_project_scanner(project) as scanner:
            assert scanner is not None
            result = scanner.scan_json(root=project, target=FullRootTarget(excludes=()))
        assert isinstance(result, JsonScanFindings)
        return {finding.rule for finding in result.findings}

    return scan


@pytest.fixture(params=["warnings", "findings"])
def surviving_batch(
    request: pytest.FixtureRequest, stream_match_json: Callable[[str], str]
) -> subprocess.CompletedProcess[str]:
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
def patch_run_tool(
    monkeypatch: pytest.MonkeyPatch,
) -> Callable[[str, subprocess.CompletedProcess[str]], None]:
    def patch(module: str, response: subprocess.CompletedProcess[str]) -> None:
        monkeypatch.setattr(
            f"rulepack.adapters.engine.ast_grep.{module}.run_tool",
            lambda **_: response,
        )

    return patch


@pytest.fixture
def inspection_root(tmp_path: Path) -> Path:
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
def _empty_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = tmp_path / "empty-path"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))


@pytest.fixture
def _time_out_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every subprocess time out, reporting no time left as POSIX can."""

    def time_out(command: list[str], **_kwargs: object) -> object:
        raise subprocess.TimeoutExpired(command, 0)

    monkeypatch.setattr(subprocess, "run", time_out)


@pytest.fixture
def _set_ast_grep_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_AST_GREP_TIMEOUT", "12.5")


@pytest.fixture
def print_path_command() -> list[str]:
    return [sys.executable, "-c", "import os; print(os.environ['PATH'])"]


@pytest.fixture
def _link_source_sgconfig_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside.yml"
    outside.write_text("ruleDirs: [rules]", encoding="utf-8")
    symlink_or_skip(link=source_work / "lint" / "sgconfig.yml", target=outside)


@pytest.fixture
def _link_rule_test_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside-test.yml"
    outside.write_bytes(
        (source_work / "lint" / "rule-tests" / "sample-error-test.yml").read_bytes()
    )
    symlink_or_skip(
        link=source_work / "lint" / "rule-tests" / "linked.yml", target=outside
    )


@pytest.fixture(
    params=[
        (
            subprocess.CompletedProcess(
                ["ast-grep"],
                2,
                '{"file":"a.py","ruleId":"no-print","severity":"warning",'
                '"message":"msg","range":{"start":{"line":0,"column":0},'
                '"end":{"line":0,"column":1}}}\n',
                "ast-grep: scan interrupted\n",
            ),
            "ast-grep: scan interrupted",
        ),
        (
            subprocess.CompletedProcess(["ast-grep"], 0, "{\n", ""),
            (
                f"{INVALID_STREAM_MESSAGE}: Invalid JSON: "
                "EOF while parsing an object at line 1 column 1"
            ),
        ),
        (
            subprocess.CompletedProcess(["ast-grep"], 1, "", ""),
            "ast-grep scan exited with code 1",
        ),
    ],
    ids=["failure-after-finding", "invalid-json", "silent-failure"],
)
def unusable_scan(
    request: pytest.FixtureRequest,
) -> tuple[subprocess.CompletedProcess[str], str]:
    return request.param


@pytest.fixture
def many_long_javascript_files(inspection_root: Path) -> list[str]:
    """500 files whose names together exceed one Windows command line."""
    names = [f"many_{index:03d}_{'a' * 70}.js" for index in range(500)]
    for name in names:
        (inspection_root / name).write_text("debugger\n", encoding="utf-8")
    return names


@pytest.fixture
def _ignore_rule_files(tmp_path: Path) -> None:
    rules = tmp_path / "rules"
    rules.mkdir()
    (rules / ".ignore").write_text("ignored*.yml\n", encoding="utf-8")
    (rules / "ignored-invalid.yml").write_text("id: [unclosed\n", encoding="utf-8")
    (rules / "ignored-encoding.yml").write_bytes(b"\xff")
    (rules / "ignored.yml").write_text(
        "id: ignored\nlanguage: Python\nmessage: Match\nrule: {pattern: pass}\n",
        encoding="utf-8",
    )


@pytest.fixture(params=["1e3", "0o12"])
def number_like_text(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def number_like_rules(
    *, number_like_text: str, source_work: Path, user_home: Path
) -> Path:
    user_rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    user_rules.mkdir(parents=True)
    for rule_file in (
        source_work / "lint" / "rules" / "sample-error.yml",
        user_rules / "personal-error.yml",
    ):
        rule_file.write_text(
            f"id: {rule_file.stem}\nlanguage: Python\nseverity: error\n"
            "message: Number\n"
            f"rule: {{kind: string_content, regex: '{number_like_text}'}}\n",
            encoding="utf-8",
        )
    (source_work / "target.py").write_text(
        f'value = "{number_like_text}"\n', encoding="utf-8"
    )
    return user_rules


@pytest.fixture(params=[("on", "on"), ('"0123"', "0123"), ('"false"', "false")])
def scalar_check_id(request: pytest.FixtureRequest, source_work: Path) -> str:
    yaml_id, check_id = request.param
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.write_text(
        check.read_text(encoding="utf-8").replace("id: sample-error", f"id: {yaml_id}"),
        encoding="utf-8",
    )
    (source_work / "target.py").write_bytes(SAMPLE_ERROR.read_bytes())
    return check_id


@pytest.fixture(params=["consumer", "source"])
def read_sgconfig_without_test_directory(
    *, request: pytest.FixtureRequest, source_work: Path, rule_engine: RuleEngine
) -> Callable[[], object]:
    checks = source_work / "lint"
    (checks / "sgconfig.yml").write_text(
        "ruleDirs: []\ntestConfigs: [{}]\n", encoding="utf-8"
    )
    if request.param == "source":
        return lambda: rule_engine.discover_source_checks(root=source_work)
    return lambda: rule_engine.load_project_checks(
        checks_dir=checks, skip_unreadable=False
    )


@pytest.fixture(
    params=[
        ("ruleDirs: [unclosed\n", "while parsing a flow sequence"),
        ("- rules\n", "the ast-grep config must be a mapping"),
    ],
    ids=["not-yaml", "not-a-mapping"],
)
def bad_sgconfig(request: pytest.FixtureRequest, tmp_path: Path) -> str:
    content, reason = request.param
    (tmp_path / "sgconfig.yml").write_text(content, encoding="utf-8")
    return reason

import shutil
import subprocess
from collections.abc import Callable
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from rulepack.engine.findings import INVALID_STREAM_MESSAGE
from rulepack.lint import StepResult
from tests.helpers import INVERTED_SAMPLE_ERROR_TEST, run_git

from .helpers import sign_payload, write_target_files


@pytest.fixture
def _set_ascii_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")


@pytest.fixture(
    params=[
        ((), True, ["local.py"]),
        (("--changed",), True, ["local.py"]),
        (("../b/other.py",), True, [str(Path("../b/other.py"))]),
        (("--changed",), False, []),
    ],
    ids=[
        "full",
        "changed",
        "explicit-sibling",
        "changed-sibling-only",
    ],
)
def nested_scan_case(
    request: pytest.FixtureRequest,
) -> tuple[tuple[str, ...], bool, list[str]]:
    return request.param


@pytest.fixture
def sample_warning_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_warning.py"


@pytest.fixture(
    params=[(), ("--base-ref", "HEAD~1")],
    ids=["changed", "committed"],
)
def scan_type_change(
    *,
    request: pytest.FixtureRequest,
    lint_sandbox: Path,
    run_lint: Callable[..., tuple[int, dict[str, Any]]],
    commit: Callable[..., None],
) -> Callable[[], tuple[int, dict[str, Any]]]:
    def scan() -> tuple[int, dict[str, Any]]:
        if "--base-ref" in request.param:
            commit(lint_sandbox)
        else:
            run_git(lint_sandbox, "add", "--all")
        return run_lint("--changed", *request.param)

    return scan


@pytest.fixture(params=[(), ("--changed",)], ids=["full", "changed"])
def scan_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture
def run_lint(
    scan: Callable[..., tuple[int, dict[str, Any]]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict[str, Any]]]:
    return partial(scan, lint_sandbox)


@pytest.fixture(
    params=[
        (
            2,
            '{"range":{"start":{"line":0,"column":0},"end":{"line":0,"column":1}}}\n',
            "ast-grep: scan interrupted",
        ),
        (
            0,
            "{\n",
            (
                f"{INVALID_STREAM_MESSAGE}: Invalid JSON: "
                "EOF while parsing an object at line 1 column 1"
            ),
        ),
        (0, "{}\n", f"{INVALID_STREAM_MESSAGE}: range: Field required"),
        (1, "", "ast-grep scan exited with code 1"),
    ],
    ids=[
        "operational-failure-after-finding",
        "invalid-json",
        "invalid-finding",
        "missing-finding",
    ],
)
def failed_json_scan_diagnostic(
    request: pytest.FixtureRequest,
) -> tuple[subprocess.CompletedProcess[str], str]:
    returncode, stdout, diagnostic = request.param
    stderr = diagnostic + "\n" if returncode == 2 else ""
    completed = subprocess.CompletedProcess(["ast-grep"], returncode, stdout, stderr)
    return completed, diagnostic


@pytest.fixture
def _stub_failed_json_scan(
    *,
    failed_json_scan_diagnostic: tuple[subprocess.CompletedProcess[str], str],
    monkeypatch: pytest.MonkeyPatch,
    lint_sandbox: Path,
) -> None:
    completed, _ = failed_json_scan_diagnostic
    monkeypatch.chdir(lint_sandbox)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: completed)


@pytest.fixture(
    params=[
        (),
        ("--changed", "--base-ref", "main"),
        ("example.js", "./--help"),
    ],
    ids=["full", "changed", "files"],
)
def scan_mode_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    arguments: tuple[str, ...] = request.param
    return arguments


@pytest.fixture
def _exclude_root_file(
    *,
    lint_sandbox: Path,
    sample_error_file: Path,
) -> None:
    """A fixture at the root that shares its name with a file under invalid/."""
    shutil.copy(sample_error_file, lint_sandbox / sample_error_file.name)
    (lint_sandbox / ".rulepack.toml").write_text(
        f'scan.exclude = ["/{sample_error_file.name}"]\n', encoding="utf-8"
    )


@pytest.fixture(
    params=[
        "ruleDirs: rules",
        "testConfigs: [{}]",
        "testConfigs: [{test_dir: rule-tests}]",
        "testConfigs: [rule-tests]",
        "customLanguages: {mojo: {}}",
        "customLanguages: {mojo: parser.so}",
    ],
    ids=[
        "rule-dirs-not-a-list",
        "test-dir-missing",
        "test-dir-field-name",
        "test-config-not-a-mapping",
        "library-path-missing",
        "language-not-a-mapping",
    ],
)
def _write_malformed_checks_dir_sgconfig(
    request: pytest.FixtureRequest, lint_sandbox: Path
) -> None:
    (lint_sandbox / "lint" / "sgconfig.yml").write_text(
        f"{request.param}\n", encoding="utf-8"
    )


@pytest.fixture
def launched_commands(monkeypatch: pytest.MonkeyPatch) -> list[list[str]]:
    """Every command launched through `subprocess.run`, which still runs."""
    commands: list[list[str]] = []
    real_run = subprocess.run

    def record(command: list[str], **options: Any) -> subprocess.CompletedProcess[Any]:
        commands.append(command)
        return real_run(command, **options)  # pylint: disable=subprocess-run-check

    monkeypatch.setattr(subprocess, "run", record)
    return commands


@pytest.fixture(params=["main", ""])
def unused_base_ref(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=["consumer", "source"])
def sgconfig_without_test_directory(
    *, request: pytest.FixtureRequest, path_consumer: Path, source_work: Path
) -> Path:
    """The consumer's or the pack source's sgconfig path."""
    root = path_consumer if request.param == "consumer" else source_work
    return root / "lint" / "sgconfig.yml"


@pytest.fixture
def _write_sgconfig_without_test_directory(
    sgconfig_without_test_directory: Path,
) -> None:
    sgconfig_without_test_directory.parent.mkdir(exist_ok=True)
    sgconfig_without_test_directory.write_text(
        "ruleDirs: []\ntestConfigs: [{}]\n", encoding="utf-8"
    )


@pytest.fixture(
    params=["id: [unclosed\n", INVERTED_SAMPLE_ERROR_TEST],
    ids=["malformed", "failing"],
)
def _break_pack_rule_tests(request: pytest.FixtureRequest, source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text(request.param, encoding="utf-8")


@pytest.fixture(params=[("on", "on"), ('"0123"', "0123"), ('"false"', "false")])
def scalar_check_id(request: pytest.FixtureRequest, source_work: Path) -> str:
    yaml_id, check_id = request.param
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.write_text(
        check.read_text(encoding="utf-8").replace("id: sample-error", f"id: {yaml_id}"),
        encoding="utf-8",
    )
    manifest = source_work / "packs.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace("sample-error", check_id),
        encoding="utf-8",
    )
    return check_id


LEGACY_SOURCE = "x = 1\nprint(1)\ny = 2\nz = 3\n"


@pytest.fixture
def legacy_file(lint_sandbox: Path, commit: Callable[..., None]) -> Path:
    """legacy.py with a print call on line 2, committed on main before a branch."""
    legacy = lint_sandbox / "legacy.py"
    legacy.write_text(LEGACY_SOURCE, encoding="utf-8")
    commit(lint_sandbox, "legacy")
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "feature")
    return legacy


@pytest.fixture(
    params=[
        (LEGACY_SOURCE.replace("z = 3", "z = 4"), []),
        ("a = 0\nb = 0\n" + LEGACY_SOURCE, []),
        (LEGACY_SOURCE + "print(1)\n", [5]),
        (LEGACY_SOURCE.replace("y = 2\n", ""), [2]),
        (LEGACY_SOURCE.replace("z = 3\n", ""), []),
    ],
    ids=[
        "other-line-edited",
        "lines-inserted-above",
        "violation-copied",
        "next-line-deleted",
        "distant-line-deleted",
    ],
)
def legacy_edit(request: pytest.FixtureRequest) -> tuple[str, list[int]]:
    """New content for legacy.py and the lines `--changed-lines` reports."""
    return request.param


@pytest.fixture
def _change_across_the_branch(
    *, lint_sandbox: Path, legacy_file: Path, commit: Callable[..., None]
) -> None:
    """Commit a print call, leave another uncommitted and write an untracked one."""
    legacy_file.write_text(LEGACY_SOURCE + "print(2)\n", encoding="utf-8")
    commit(lint_sandbox)
    legacy_file.write_text(LEGACY_SOURCE + "print(2)\nprint(3)\n", encoding="utf-8")
    (lint_sandbox / "added.py").write_text("print(4)\n", encoding="utf-8")


@pytest.fixture
def _fail_line_diff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make Git fail only when asked for changed lines."""
    real_run = subprocess.run

    def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[Any]:
        if "-U0" in command:
            return subprocess.CompletedProcess(command, 128, b"", b"fatal: broken")
        return real_run(command, **options)  # pylint: disable=subprocess-run-check

    monkeypatch.setattr(subprocess, "run", run)


@pytest.fixture
def _interrupt_ast_grep(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make ast-grep fail while Git still runs."""
    real_run = subprocess.run

    def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[Any]:
        if command[0] != "git":
            return subprocess.CompletedProcess(command, 2, "", "scan interrupted\n")
        return real_run(command, **options)  # pylint: disable=subprocess-run-check

    monkeypatch.setattr(subprocess, "run", run)


@pytest.fixture
def unborn_file(lint_sandbox: Path) -> Path:
    """A staged, clean target.py in a repository with no commits."""
    run_git(lint_sandbox, "update-ref", "-d", "HEAD")
    target = lint_sandbox / "target.py"
    target.write_text("x = 1\n", encoding="utf-8")
    run_git(lint_sandbox, "add", target.name)
    return target


@pytest.fixture
def exclusion_files() -> list[str]:
    return [
        "root.py",
        "vendor.py",
        "vendor/a.py",
        "sub/vendor/a.py",
        ".hidden/a.py",
        "src/a.py",
        "src/deep/b.py",
    ]


@pytest.fixture
def _write_exclusion_repository(
    *,
    git_repository: Path,
    write_rule: Callable[..., None],
    exclusion_files: list[str],
) -> None:
    """A repo whose one check matches every file in exclusion_files."""
    write_rule(
        "id: sample\nlanguage: Python\nseverity: error\nmessage: Sample\n"
        "rule: {pattern: print($A)}\n"
    )
    (git_repository / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )
    write_target_files(git_repository, *exclusion_files)


ANY_VENDOR = {"vendor/a.py", "sub/vendor/a.py"}
ALL_IN_DIRECTORIES = ANY_VENDOR | {".hidden/a.py", "src/a.py", "src/deep/b.py"}
# Each scan.exclude pattern and the files it hides.
EXCLUSIONS: list[tuple[str, set[str]]] = [
    ("vendor", ANY_VENDOR),
    ("/vendor", {"vendor/a.py"}),
    ("src/", {"src/a.py", "src/deep/b.py"}),
    ("src/*.py", {"src/a.py"}),
    ("**/a.py", ALL_IN_DIRECTORIES - {"src/deep/b.py"}),
    ("{vendor,src}/", ALL_IN_DIRECTORIES - {".hidden/a.py"}),
    ("Vendor", set()),
    (".hidden", {".hidden/a.py"}),
    ("src/**/", {"src/deep/b.py"}),
    ("**//", ALL_IN_DIRECTORIES),
    ("vendor//", set()),
    ("*//a.py ", set()),
    ("vendor\\/", ANY_VENDOR),
    ("vendor ", ANY_VENDOR),
    ("vendor\t", set()),
    ("vendor\\ ", set()),
    ("vendor\\  ", set()),
    ("", set()),
    ("/", set()),
]


@pytest.fixture(params=EXCLUSIONS, ids=[repr(pattern) for pattern, _ in EXCLUSIONS])
def exclusion_case(request: pytest.FixtureRequest) -> tuple[str, set[str]]:
    case: tuple[str, set[str]] = request.param
    return case


@pytest.fixture
def _write_new_file_and_local_print_check(locked_consumer: Path) -> None:
    """An untracked new.py that the pack check and a local warning both match."""
    checks = locked_consumer / "lint"
    (checks / "rules").mkdir(parents=True)
    (checks / "sgconfig.yml").write_text("ruleDirs: [rules]\n", encoding="utf-8")
    (checks / "rules" / "local-print.yml").write_text(
        "id: local-print\nlanguage: Python\nseverity: warning\nmessage: Print\n"
        "rule: {pattern: print($A)}\n",
        encoding="utf-8",
    )
    (locked_consumer / "new.py").write_text(
        "try:\n    print(1)\nexcept:\n    raise\n", encoding="utf-8"
    )


@pytest.fixture(
    params=[
        (
            '\n[pack_overrides]\ndisable = ["sample-error"]\n',
            {("local-print", "warning")},
        ),
        (
            '\n[pack_overrides.severity]\nsample-error = "info"\n',
            {("local-print", "warning"), ("sample-error", "info")},
        ),
    ],
    ids=["disabled", "severity-override"],
)
def rule_selection_case(
    request: pytest.FixtureRequest,
) -> tuple[str, set[tuple[str, str]]]:
    """Config to append and the rules and severities it leaves on new.py."""
    case: tuple[str, set[tuple[str, str]]] = request.param
    return case


@pytest.fixture
def report_rules_per_mode(
    locked_consumer: Path, scan: Callable[..., tuple[int, dict[str, Any]]]
) -> Callable[[], list[set[tuple[str, str]]]]:
    """new.py's rules and severities in a full, explicit and changed scan."""

    def report() -> list[set[tuple[str, str]]]:
        return [
            {
                (finding.rule or "", finding.severity or "")
                for finding in StepResult.model_validate(
                    scan(locked_consumer, *arguments)[1]["scan"]
                ).findings
                if Path(finding.file or "").name == "new.py"
            }
            for arguments in ((), ("new.py",), ("--changed", "--base-ref", "HEAD"))
        ]

    return report


@pytest.fixture(
    params=[
        lambda _entry: None,
        lambda _entry: b"",
        lambda entry: entry[: len(entry) // 2],
        lambda entry: entry.replace(b"sample-error", b"sample-other"),
        lambda _entry: sign_payload(b"{}"),
    ],
    ids=["deleted", "emptied", "truncated", "hash-mismatch", "invalid-model"],
)
def damage_entry(request: pytest.FixtureRequest) -> Callable[[Path], None]:
    def damage(path: Path) -> None:
        content = request.param(path.read_bytes())
        if content is None:
            path.unlink()
        else:
            path.write_bytes(content)

    return damage


@pytest.fixture
def _write_file_at_catalog_directory(tmp_path: Path) -> None:
    """A file where the catalog cache wants its folder, so nothing can be stored."""
    (tmp_path / "cache" / "rulepack").mkdir(parents=True, exist_ok=True)
    (tmp_path / "cache" / "rulepack" / "catalogs").touch()


@pytest.fixture
def shared_check_file(locked_consumer: Path) -> Path:
    return locked_consumer / "shared" / "local.yml"


@pytest.fixture
def _write_shared_check(locked_consumer: Path, shared_check_file: Path) -> None:
    """A repo check outside lint/ that never matches, under its own ID."""
    (locked_consumer / "lint").mkdir()
    (locked_consumer / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [../shared]\n", encoding="utf-8"
    )
    shared_check_file.parent.mkdir()
    shared_check_file.write_text(
        "id: other-check\nlanguage: Python\nseverity: error\n"
        "message: Local rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )

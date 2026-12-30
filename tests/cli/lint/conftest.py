import shutil
from collections.abc import Callable
from functools import partial
from pathlib import Path

import pytest

from tests.cli.helpers import RunScan, parse_findings
from tests.helpers.integration import run_git

from .helpers import write_target_files


@pytest.fixture
def _set_ascii_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "ascii")


@pytest.fixture
def sample_warning_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_warning.py"


@pytest.fixture
def run_lint(scan: RunScan, lint_sandbox: Path) -> RunScan:
    return partial(scan, lint_sandbox)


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


LEGACY_SOURCE = "x = 1\nprint(1)\ny = 2\nz = 3\n"


@pytest.fixture
def legacy_file(lint_sandbox: Path, commit: Callable[..., None]) -> Path:
    """legacy.py with a print call on line 2, committed on main before a branch."""
    legacy = lint_sandbox / "legacy.py"
    legacy.write_text(LEGACY_SOURCE, encoding="utf-8")
    commit(lint_sandbox, "legacy")
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "feature")
    return legacy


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
    locked_consumer: Path, scan: RunScan
) -> Callable[[], list[set[tuple[str, str]]]]:
    """new.py's rules and severities in a full, explicit and changed scan."""

    def report() -> list[set[tuple[str, str]]]:
        return [
            {
                (finding.rule, finding.severity)
                for finding in parse_findings(
                    scan(locked_consumer, *arguments)[1]["scan"]
                )
                if Path(finding.file).name == "new.py"
            }
            for arguments in ((), ("new.py",), ("--changed", "--base-ref", "HEAD"))
        ]

    return report

from pathlib import Path

import pytest

from tests.e2e.helpers import CliProject
from tests.helpers.integration import run_git

from .helpers import write_target_files


@pytest.fixture
def sample_warning_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_warning.py"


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
    request: pytest.FixtureRequest, lint_project: CliProject
) -> None:
    lint_project.write_text("lint/sgconfig.yml", f"{request.param}\n")


LEGACY_SOURCE = "x = 1\nprint(1)\ny = 2\nz = 3\n"


@pytest.fixture
def _change_across_the_branch(lint_project: CliProject) -> None:
    lint_project.write_text("legacy.py", LEGACY_SOURCE)
    lint_project.commit("legacy")
    run_git(lint_project.root, "checkout", "--quiet", "-b", "feature")
    lint_project.write_text("legacy.py", LEGACY_SOURCE + "print(2)\n")
    lint_project.commit()
    lint_project.write_text("legacy.py", LEGACY_SOURCE + "print(2)\nprint(3)\n")
    lint_project.write_text("added.py", "print(4)\n")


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
    git_project: CliProject, exclusion_files: list[str]
) -> None:
    git_project.write_rule(
        "id: sample\nlanguage: Python\nseverity: error\nmessage: Sample\n"
        "rule: {pattern: print($A)}\n"
    )
    git_project.write_text("lint/sgconfig.yml", "ruleDirs: [rules]\n")
    write_target_files(git_project.root, *exclusion_files)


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
    case: tuple[str, set[tuple[str, str]]] = request.param
    return case

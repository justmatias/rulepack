from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.engine import Finding
from rulepack.lint import iter_local_checks, merged_sgconfig
from rulepack.packs import sources
from rulepack.sgconfig import Sgconfig
from tests import init_git_repository, run_git


@pytest.fixture
def feature_repository(tmp_path: Path) -> Path:
    """A real git repo with a.py, b.py and notes.txt on main, checked out on feature."""
    repository = tmp_path / "feature"
    repository.mkdir()
    for name in ("a.py", "b.py", "notes.txt"):
        (repository / name).write_text("x = 1\n", encoding="utf-8")
    init_git_repository(repository)
    run_git(repository, "checkout", "--quiet", "-b", "feature")
    return repository


@pytest.fixture(params=["untracked", "changed", "staged"])
def path_selection(request: pytest.FixtureRequest) -> str:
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


@pytest.fixture
def _commit_unrelated_history(feature_repository: Path) -> None:
    """Commit the feature branch's files again, with no history shared with main."""
    run_git(feature_repository, "checkout", "--quiet", "--orphan", "unrelated")
    run_git(feature_repository, "commit", "--quiet", "-m", "unrelated")


@pytest.fixture(params=["error", "warning", "info", "hint"])
def finding_at_each_severity(request: pytest.FixtureRequest) -> Finding:
    return Finding(
        file="target.py", line=1, rule="sample", severity=request.param, message="m"
    )


@pytest.fixture(params=["added.py", "before\u2028after.py"])
def staged_filename(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[
        lambda text: text.replace("id: sample-error\n", ""),
        lambda text: text + "---\n{}\n",
    ],
    ids=["missing-id", "empty-rule"],
)
def _write_pack_rule_without_id(
    request: pytest.FixtureRequest, source_work: Path
) -> None:
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.write_text(request.param(check.read_text()), encoding="utf-8")


@pytest.fixture
def _break_pack_rule_tests(source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text("id: [unclosed\n", encoding="utf-8")


@pytest.fixture
def _write_pack_rule_test_as_a_list(source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text("- id: sample-error\n", encoding="utf-8")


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


@pytest.fixture
def _move_source_checks_to_custom_folder(source_work: Path) -> None:
    (source_work / "lint").rename(source_work / "custom")
    (source_work / ".rulepack.toml").write_text(
        'checks_dir = "custom"\n', encoding="utf-8"
    )


@pytest.fixture(
    params=[
        ("packs.toml", "[packs\n", "packs.toml"),
        (".rulepack.toml", "checks_dir = 1\n", "invalid checks_dir path"),
        (".rulepack.toml", 'checks_dir = "missing"\n', "no checks at"),
        ("lint/sgconfig.yml", "ruleDirs: 1\n", "sgconfig.yml"),
    ],
    ids=["manifest", "checks-dir", "missing-checks-dir", "sgconfig"],
)
def broken_source_message(request: pytest.FixtureRequest, source_work: Path) -> str:
    """Break one source file; return the text its error must contain."""
    name, content, message = request.param
    (source_work / name).write_text(content, encoding="utf-8")
    return message


@pytest.fixture(
    params=[
        ("python-core", "select packs as '<source>/<pack>'"),
        ("missing/python-core", "no source named 'missing'"),
    ],
    ids=["no-source", "unknown-source"],
)
def invalid_pack_message(request: pytest.FixtureRequest, path_consumer: Path) -> str:
    """Select a pack that cannot exist; return the text its error must contain."""
    name, message = request.param
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("team/python-core", name),
        encoding="utf-8",
    )
    return message


@pytest.fixture(params=["[]", '["team/*"]'], ids=["empty", "wildcard"])
def empty_pack_selection(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=['disable = ["missing"]', 'severity = { missing = "warning" }'],
    ids=["disable", "severity"],
)
def unknown_check_override(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _link_source_sgconfig_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside.yml"
    outside.write_text("ruleDirs: [rules]", encoding="utf-8")
    try:
        (source_work / "lint" / "sgconfig.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


@pytest.fixture
def _write_user_rules(tmp_path: Path, source_work: Path) -> None:
    """A personal rule and one that reuses the pack's sample-error id."""
    directory = tmp_path / "user-rules"
    directory.mkdir()
    pack_check = (source_work / "lint" / "rules" / "sample-error.yml").read_text(
        encoding="utf-8"
    )
    for rule_id in ("personal-error", "sample-error"):
        rule = "\n".join(
            "message: Personal rule finding" if line.startswith("message:") else line
            for line in pack_check.splitlines()
        )
        (directory / f"{rule_id}.yml").write_text(
            rule.replace("id: sample-error", f"id: {rule_id}"), encoding="utf-8"
        )


@pytest.fixture
def user_rules(
    tmp_path: Path,
    _write_user_rules: None,  # pylint: disable=unused-argument  # the rules exist first
) -> Path:
    return tmp_path / "user-rules"


@pytest.fixture
def invalid_rule_path(tmp_path: Path) -> Path:
    return tmp_path / "lint" / "rules" / "invalid.yml"


@pytest.fixture(
    params=[
        "language: Python\n",
        "- id: example\n",
        "id: 123\n",
        "id: ''\n",
        "id: false\n",
    ],
    ids=["missing-id", "non-mapping", "numeric-id", "empty-id", "boolean-id"],
)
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
    *, request: pytest.FixtureRequest, tmp_path: Path, invalid_rule_path: Path
) -> Callable[[], object]:
    """Reads the rule folder the way one of rulepack's rule readers does."""
    rules = invalid_rule_path.parent
    readers = {
        "project": lambda: list(iter_local_checks(Sgconfig(rule_directories=[rules]))),
        "pack": lambda: sources.discover_source_checks(tmp_path),
        "pack-test": lambda: merged_sgconfig.read_pack_test_cases(
            invalid_rule_path, {"example"}
        ),
        "user": lambda: merged_sgconfig.read_user_checks(rules),
    }
    return readers[request.param]

from collections.abc import Callable
from pathlib import Path
from typing import NoReturn

import pytest

from rulepack.engine import ToolNotFoundError
from rulepack.packs import PackCheck
from rulepack.packs.catalog import discovery
from rulepack.rules import merged_sgconfig
from rulepack.sgconfig import Sgconfig
from rulepack.verify import source_packs

from .helpers import build_rule_document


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


@pytest.fixture(
    params=[
        ("packs.toml", "[packs\n", "packs.toml"),
        ("lint/sgconfig.yml", "ruleDirs: 1\n", "sgconfig.yml"),
    ],
    ids=["manifest", "sgconfig"],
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
def user_home(tmp_path: Path) -> Path:
    """An isolated home directory, so `find_user_rules` finds only fixture rules."""
    return tmp_path / "home"


@pytest.fixture
def _write_user_rules(user_home: Path, source_work: Path) -> None:
    """A personal rule and one that reuses the pack's sample-error id."""
    directory = user_home / ".config" / "rulepack" / "lint" / "rules"
    directory.mkdir(parents=True)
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
    user_home: Path,
    _write_user_rules: None,  # pylint: disable=unused-argument  # the rules exist first
) -> Path:
    return user_home / ".config" / "rulepack" / "lint" / "rules"


@pytest.fixture
def _point_home_at_user_rules(
    *,
    user_rules: Path,  # pylint: disable=unused-argument  # the rules exist first
    user_home: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Make `find_user_rules` discover the fixture rules from `--personal-rules`."""
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(user_home))


@pytest.fixture
def invalid_rule_path(tmp_path: Path) -> Path:
    return tmp_path / "lint" / "rules" / "invalid.yml"


@pytest.fixture
def _write_local_check_with_pack_id(locked_consumer: Path) -> None:
    """The repo's own sample-error, which never matches."""
    checks = locked_consumer / "lint"
    (checks / "rules").mkdir(parents=True)
    (checks / "sgconfig.yml").write_text("ruleDirs: [rules]\n", encoding="utf-8")
    (checks / "rules" / "local.yml").write_text(
        "id: sample-error\nlanguage: Python\nseverity: error\n"
        "message: Local rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )


@pytest.fixture
def outside_rule(locked_consumer: Path) -> Path:
    return locked_consumer.parent / "shared-rules" / "shared.yml"


@pytest.fixture
def _write_local_check_outside_repository(
    locked_consumer: Path, outside_rule: Path
) -> None:
    checks = locked_consumer / "lint"
    checks.mkdir()
    (checks / "sgconfig.yml").write_text(
        f"ruleDirs: ['{outside_rule.parent.as_posix()}']\n", encoding="utf-8"
    )
    outside_rule.parent.mkdir()
    outside_rule.write_text(
        "id: shared-rule\nlanguage: Python\nseverity: error\n"
        "message: Shared rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )


@pytest.fixture
def local_ignore_file(locked_consumer: Path) -> Path:
    return locked_consumer / "lint" / "rules" / ".ignore"


@pytest.fixture
def _ignore_local_check_with_pack_id(
    local_ignore_file: Path,
    _write_local_check_with_pack_id: None,  # pylint: disable=unused-argument  # the rule folder exists first
) -> None:
    """An ignore file that makes ast-grep skip the repo's sample-error."""
    local_ignore_file.write_text("local.yml\n", encoding="utf-8")


@pytest.fixture(
    params=[
        "language: Python\n",
        "- id: example\n",
        "id: 123\n",
        "id: ''\n",
        "id: false\n",
        "id: [example]\n",
    ],
    ids=[
        "missing-id",
        "non-mapping",
        "numeric-id",
        "empty-id",
        "boolean-id",
        "list-id",
    ],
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

    def check_pack_tests() -> list[str]:
        (tmp_path / "packs.toml").touch()
        (rules.parent / "sgconfig.yml").write_text(
            "ruleDirs: []\ntestConfigs: [{testDir: rules}]\n", encoding="utf-8"
        )
        return source_packs.check_source_packs(tmp_path)

    readers = {
        "project": lambda: list(
            Sgconfig(rule_directories=[rules]).iter_rule_documents()
        ),
        "pack": lambda: discovery.discover_source_checks(tmp_path),
        "pack-test": check_pack_tests,
        "user": lambda: merged_sgconfig.read_user_checks(rules),
    }
    return readers[request.param]


@pytest.fixture
def pack_checks() -> Callable[..., dict[str, PackCheck]]:
    """Builds pack checks with the given IDs, all from one source."""

    def build(*check_ids: str) -> dict[str, PackCheck]:
        return {
            check_id: PackCheck(
                pack="team/core",
                document=build_rule_document(check_id),
                commit=None,
            )
            for check_id in check_ids
        }

    return build


@pytest.fixture(
    params=[
        (set(), [], [["personal"]]),
        ({"personal"}, [], []),
        (set(), ["pack-check"], [["pack-check", "personal"]]),
        ({"pack-check"}, ["pack-check"], [["personal"]]),
    ],
    ids=["pack-wins", "project-wins", "disabled-pack-yields", "project-beats-all"],
)
def personal_rule_precedence(
    request: pytest.FixtureRequest,
) -> tuple[set[str], list[str], list[list[str]]]:
    """Loaded project IDs, disabled pack IDs, and the personal rule IDs that run."""
    return request.param


@pytest.fixture
def standalone_sgconfig(path_consumer: Path) -> Path:
    """The consumer's own sgconfig, with no packs selected."""
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace('["team/python-core"]', "[]"),
        encoding="utf-8",
    )
    checks = path_consumer / "lint"
    (checks / "rules").mkdir(parents=True)
    path = checks / "sgconfig.yml"
    path.write_text("ruleDirs: [rules]\n", encoding="utf-8")
    return path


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
def _remove_ast_grep(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_not_found(name: str) -> str:
        raise ToolNotFoundError(f"{name} not found")

    monkeypatch.setattr("rulepack.engine.inspection.find_tool", raise_not_found)


@pytest.fixture
def _fail_ast_grep_launch(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_launch_error(*, command: list[str], root: Path) -> NoReturn:
        raise OSError("[WinError 206] The filename or extension is too long")

    monkeypatch.setattr("rulepack.engine.inspection.run_tool", raise_launch_error)

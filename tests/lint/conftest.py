import json
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from rulepack.engine import INVALID_STREAM_MESSAGE, Finding
from rulepack.lint import StepResult, iter_local_checks, merged_sgconfig
from rulepack.packs import sources
from rulepack.sgconfig import Sgconfig
from tests import (
    SAMPLE_CHECKS,
    init_git_repository,
    run_git,
    write_source,
)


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


@pytest.fixture(
    params=[
        ((), True, ["local.py"]),
        (("--changed",), True, ["local.py"]),
        (("--changed", "--staged"), True, ["local.py"]),
        (("--files", "../b/other.py"), True, [str(Path("../b/other.py"))]),
        (("--changed",), False, []),
        (("--changed", "--staged"), False, []),
    ],
    ids=[
        "full",
        "changed",
        "staged",
        "explicit-sibling",
        "changed-sibling-only",
        "staged-sibling-only",
    ],
)
def nested_scan_case(
    request: pytest.FixtureRequest,
) -> tuple[tuple[str, ...], bool, list[str]]:
    return request.param


@pytest.fixture
def sample_error_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_error.py"


@pytest.fixture(params=["untracked", "changed", "staged"])
def path_selection(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def sample_warning_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_warning.py"


@pytest.fixture(
    params=[(), ("--staged",), ("--base-ref", "HEAD~1")],
    ids=["changed", "staged", "committed"],
)
def scan_type_change(
    *,
    request: pytest.FixtureRequest,
    lint_sandbox: Path,
    run_lint: Callable[..., tuple[int, dict]],
    commit: Callable[..., None],
) -> Callable[[], tuple[int, dict]]:
    def scan() -> tuple[int, dict]:
        if "--base-ref" in request.param:
            commit(lint_sandbox)
        else:
            run_git(lint_sandbox, "add", "--all")
        return run_lint("--changed", *request.param)

    return scan


@pytest.fixture(params=[(), ("--changed",)], ids=["full", "changed"])
def scan_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture(params=["on", "off", "yes", "no", "2024-01-01", "0o7"])
def unquoted_test_directory_name(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def scan_print_target(
    lint_sandbox: Path, run_rulepack: Callable[..., subprocess.CompletedProcess[str]]
) -> Callable[[str], Finding]:
    """Scan a file whose one print() call matches sample-warning, with a JSON flag."""
    (lint_sandbox / "target.py").write_text("print(1)\n", encoding="utf-8")

    def scan(json_flag: str) -> Finding:
        completed = run_rulepack(
            "lint",
            json_flag,
            "--files",
            "target.py",
            working_directory=lint_sandbox,
        )
        assert completed.returncode == 1
        report = TypeAdapter(dict[str, StepResult]).validate_json(completed.stdout)
        [finding] = report["scan"].findings
        return finding

    return scan


@pytest.fixture
def run_lint(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict]]:
    def run(*arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "lint", "--json", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture
def run_test(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict]]:
    def run(*arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "test", "--json", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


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
    monkeypatch.setattr("rulepack.lint.steps.run_tool", lambda **kwargs: completed)


@pytest.fixture
def run_detailed_lint(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], lint_sandbox: Path
) -> Callable[..., tuple[int, dict]]:
    def run(*arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "lint", "--json-details", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


@pytest.fixture(
    params=[
        (),
        ("--changed", "--base-ref", "main"),
        ("--files", "example.js", "./--help"),
    ],
    ids=["full", "changed", "files"],
)
def scan_mode_arguments(request: pytest.FixtureRequest) -> tuple[str, ...]:
    arguments: tuple[str, ...] = request.param
    return arguments


@pytest.fixture
def _clean_invalid_fixtures(lint_sandbox: Path) -> None:
    for path in (lint_sandbox / "invalid").rglob("*.py"):
        path.write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def declare_invalid_fixture(lint_sandbox: Path) -> Callable[[str], None]:
    """Point the sandbox's [fixtures].invalid at one other path."""

    def declare(name: str) -> None:
        config = lint_sandbox / ".rulepack.toml"
        content = config.read_text(encoding="utf-8")
        config.write_text(
            content.replace('invalid = ["invalid"]', f'invalid = ["{name}"]'),
            encoding="utf-8",
        )

    return declare


@pytest.fixture
def _declare_missing_fixture(declare_invalid_fixture: Callable[[str], None]) -> None:
    declare_invalid_fixture("missing")


@pytest.fixture
def _declare_root_fixture(
    *,
    lint_sandbox: Path,
    sample_error_file: Path,
    declare_invalid_fixture: Callable[[str], None],
) -> None:
    """A fixture at the root that shares its name with a file under invalid/."""
    shutil.copy(sample_error_file, lint_sandbox / sample_error_file.name)
    declare_invalid_fixture(sample_error_file.name)


@pytest.fixture
def _move_checks_to_custom_folder(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint").rename(lint_sandbox / "checks")
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        'checks_dir = "checks"\n' + config.read_text(encoding="utf-8"),
        encoding="utf-8",
    )


@pytest.fixture
def _write_sgconfig_without_tests_to_checks_dir(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )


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


@pytest.fixture(
    params=[("test", "--only", "rules"), ("lint",), ("test", "--only", "fixtures")],
    ids=["rules", "scan", "fixtures"],
)
def ast_grep_command(request: pytest.FixtureRequest) -> tuple[str, ...]:
    """A rulepack command that runs ast-grep with the merged sgconfig."""
    command: tuple[str, ...] = request.param
    return command


@pytest.fixture
def _commit_unrelated_history(feature_repository: Path) -> None:
    """Commit the feature branch's files again, with no history shared with main."""
    run_git(feature_repository, "checkout", "--quiet", "--orphan", "unrelated")
    run_git(feature_repository, "commit", "--quiet", "-m", "unrelated")


@pytest.fixture
def _nest_failing_rule_test(lint_sandbox: Path) -> None:
    """Move the rule tests one folder down and make sample-error's test fail."""
    tests = lint_sandbox / "lint" / "rule-tests"
    nested = tests / "nested"
    nested.mkdir()
    for path in tests.glob("*.yml"):
        path.rename(nested / path.name)
    test = nested / "sample-error-test.yml"
    bare_except = "valid:\n  - |\n    try:\n        run()\n    except:\n        pass"
    test.write_text(
        test.read_text(encoding="utf-8").replace("valid:", bare_except, 1),
        encoding="utf-8",
    )


@pytest.fixture
def _remove_rule_tests_leaving_a_subfolder(lint_sandbox: Path) -> None:
    tests = lint_sandbox / "lint" / "rule-tests"
    for path in tests.glob("*.yml"):
        path.unlink()
    (tests / "nested").mkdir()


@pytest.fixture
def sarif_path(lint_sandbox: Path) -> Path:
    return lint_sandbox / "reports" / "lint.sarif"


@pytest.fixture
def run_sarif_lint(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    lint_sandbox: Path,
    sarif_path: Path,
) -> Callable[..., subprocess.CompletedProcess[str]]:
    """Run the scan step, writing its SARIF report to sarif_path."""

    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        return run_rulepack(
            "lint",
            "--sarif",
            str(sarif_path),
            *arguments,
            working_directory=lint_sandbox,
        )

    return run


@pytest.fixture(params=["--json", "--json-details"])
def json_flag(request: pytest.FixtureRequest) -> str:
    flag: str = request.param
    return flag


@pytest.fixture(params=["hint", "info", "warning", "error"])
def _write_function_rule(request: pytest.FixtureRequest, lint_sandbox: Path) -> None:
    """A rule that fires once on valid/greeting.py, at each enabled severity."""
    (lint_sandbox / "lint" / "rules" / "function-definition.yml").write_text(
        f"id: function-definition\nlanguage: Python\nseverity: {request.param}\n"
        "message: Function found\nrule:\n  kind: function_definition\n",
        encoding="utf-8",
    )


@pytest.fixture
def _copy_findings_to_non_ascii_path(
    *, lint_sandbox: Path, sample_error_file: Path, sample_warning_file: Path
) -> None:
    folder = lint_sandbox / "valid" / "módulo"
    folder.mkdir()
    shutil.copy(sample_error_file, folder / "errör.py")
    shutil.copy(sample_warning_file, folder / "wärning.py")
    (folder / "ünïcode.py").write_text('x = "ñé"; print("ñ")\n', encoding="utf-8")


@pytest.fixture
def non_ascii_finding_locations(
    _copy_findings_to_non_ascii_path: None,  # pylint: disable=unused-argument  # files exist first
) -> list[tuple[str, str, int]]:
    """The rule, path and line of each finding in the non-ASCII files."""
    return [
        ("sample-error", "valid/módulo/errör.py", 4),
        ("sample-warning", "valid/módulo/wärning.py", 2),
        ("sample-warning", "valid/módulo/ünïcode.py", 1),
    ]


@pytest.fixture
def _write_stale_sarif_report(sarif_path: Path) -> None:
    sarif_path.parent.mkdir()
    sarif_path.write_text("stale", encoding="utf-8")


@pytest.fixture
def _stage_warning_then_clean_working_copy(
    lint_sandbox: Path, sample_warning_file: Path
) -> None:
    """Stage a file with a warning, then remove the warning from the working copy."""
    target = lint_sandbox / "valid" / "staged.py"
    shutil.copy(sample_warning_file, target)
    run_git(lint_sandbox, "add", "valid/staged.py")
    target.write_text("x = 1\n", encoding="utf-8")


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
def lint_source_packs(
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]], source_work: Path
) -> Callable[[], tuple[int, dict]]:
    def run() -> tuple[int, dict]:
        completed = run_rulepack(
            "test", "--only", "packs", "--json", working_directory=source_work
        )
        assert "Traceback" not in completed.stderr
        return completed.returncode, json.loads(completed.stdout)["packs"]

    return run


@pytest.fixture
def _list_missing_check(source_work: Path) -> None:
    write_source(root=source_work, packs={"python-core": ["sample-error"], "core": []})
    manifest = source_work / "packs.toml"
    manifest.write_text(
        manifest.read_text(encoding="utf-8").replace(
            "checks = []", 'checks = ["typo-check"]'
        ),
        encoding="utf-8",
    )


@pytest.fixture
def _rename_check_file(source_work: Path) -> None:
    check = source_work / "lint" / "rules" / "sample-error.yml"
    check.rename(check.with_name("different.yaml"))


@pytest.fixture
def _move_source_checks_to_custom_folder(source_work: Path) -> None:
    (source_work / "lint").rename(source_work / "custom")
    (source_work / ".rulepack.toml").write_text(
        'checks_dir = "custom"\n', encoding="utf-8"
    )


@pytest.fixture
def _add_unlisted_check(source_work: Path) -> None:
    shutil.copy(
        SAMPLE_CHECKS / "rules" / "sample-warning.yml", source_work / "lint" / "rules"
    )


@pytest.fixture
def _mark_unlisted_check_private(
    _add_unlisted_check: None,  # pylint: disable=unused-argument  # the check exists first
    source_work: Path,
) -> None:
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"]},
        manifest='private = ["sample-warning"]\n',
    )


@pytest.fixture
def _remove_manifest(source_work: Path) -> None:
    (source_work / "packs.toml").unlink()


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
def _require_examples(source_work: Path) -> None:
    (source_work / ".rulepack.toml").write_text(
        "[source_lint]\nrequire_examples = true\n", encoding="utf-8"
    )


@pytest.fixture
def _export_check_without_tests(source_work: Path) -> None:
    write_source(
        root=source_work, packs={"python-core": ["sample-error", "sample-warning"]}
    )
    (source_work / "lint" / "rule-tests" / "sample-warning-test.yml").unlink()


@pytest.fixture(params=["", "invalid: true\n"], ids=["missing", "not-a-list"])
def _remove_invalid_examples(request: pytest.FixtureRequest, source_work: Path) -> None:
    test = source_work / "lint" / "rule-tests" / "sample-error-test.yml"
    test.write_text(
        test.read_text(encoding="utf-8").partition("invalid:")[0] + request.param,
        encoding="utf-8",
    )


@pytest.fixture
def _split_examples_across_nested_files(source_work: Path) -> None:
    """sample-error's valid case in one file, its invalid case in another's second document."""
    tests = source_work / "lint" / "rule-tests"
    (tests / "sample-error-test.yml").unlink()
    (tests / "nested").mkdir()
    (tests / "nested" / "valid.yml").write_text(
        "id: sample-error\nvalid: ['x = 1']\n", encoding="utf-8"
    )
    (tests / "nested" / "invalid.yml").write_text(
        "id: private-check\nvalid: ['x = 1']\n---\n"
        "id: sample-error\ninvalid: ['try: run()\nexcept: pass']\n",
        encoding="utf-8",
    )


@pytest.fixture
def _link_rule_test_outside(tmp_path: Path, source_work: Path) -> None:
    outside = tmp_path / "outside-test.yml"
    outside.write_bytes(
        (source_work / "lint" / "rule-tests" / "sample-error-test.yml").read_bytes()
    )
    try:
        (source_work / "lint" / "rule-tests" / "linked.yml").symlink_to(outside)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")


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

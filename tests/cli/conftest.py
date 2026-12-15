import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, create_autospec

import pytest
from pydantic import TypeAdapter

from rulepack.cli import init as init_cli
from rulepack.engine import INVALID_STREAM_MESSAGE, Finding
from rulepack.lint import StepResult
from tests import publish_source, read_head_commit, run_git
from tests.init.helpers import EditedFile, TerminalInput, UnusableConfig
from tests.packs.helpers import UnbuildablePack, append_git_sources

from .helpers import write_user_rule


@pytest.fixture
def scan_paths() -> list[str]:
    return [
        "adjacent.py",
        "./-bad.py",
        "bad1.py",
        "bad[1].py",
        "cases{a,b}/bad.py",
        "sub/cases{a,b}/bad.py",
        "generated.py",
        "root.py",
        "src/bad.py",
        "src/sub/bad.py",
        "sub/cache/bad.py",
        "sub/generated.py",
        "sub/root.py",
        "sub/vendor/bad.py",
    ]


@pytest.fixture
def _stage_scan_files(lint_sandbox: Path, scan_paths: list[str]) -> None:
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        'scan.exclude = ["src/*.py", "**/generated.py", "/root.py", "vendor", "cache/"]\n'
        'fixtures.invalid = ["invalid", "-bad.py", "bad[1].py", "cases{a,b}"]\n',
        encoding="utf-8",
    )
    for name in scan_paths:
        path = lint_sandbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print(1)\n", encoding="utf-8")
    run_git(lint_sandbox, "add", "--", *scan_paths)


@pytest.fixture
def _write_broken_rule(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "rules" / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )


@pytest.fixture
def sample_error_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_error.py"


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
def _move_checks_to_custom_folder(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint").rename(lint_sandbox / "checks")
    config = lint_sandbox / ".rulepack.toml"
    config.write_text(
        'checks_dir = "checks"\n' + config.read_text(encoding="utf-8"),
        encoding="utf-8",
    )


@pytest.fixture(params=[["--help"], ["version", "--help"]])
def help_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def write_rule(git_repository: Path) -> Callable[..., None]:
    """Write one file to the repo's lint/rules folder."""

    def write(content: str, name: str = "sample.yml") -> None:
        rules = git_repository / "lint" / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / name).write_text(content, encoding="utf-8")

    return write


@pytest.fixture(
    params=[
        "sg: summary|rule: effectiveRuleCount=1,skippedRuleCount=0\n",
        "sg: entity|rule|sample: finalSeverity=Hint\n",
    ],
    ids=["no-severity-line", "no-rule-summary"],
)
def _stub_unrecognized_inspect_output(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    completed = subprocess.CompletedProcess(["ast-grep"], 0, "", request.param)
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: completed)


@pytest.fixture
def _isolate_temp_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))


@pytest.fixture(autouse=True)
def user_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    return home


@pytest.fixture
def _write_personal_rule(user_home: Path, sample_repository: Path) -> None:
    write_user_rule(
        user_home=user_home,
        lint_sandbox=sample_repository,
        rule_id="personal-error",
    )


@pytest.fixture
def _write_conflicting_personal_rule(user_home: Path, lint_sandbox: Path) -> None:
    write_user_rule(
        user_home=user_home, lint_sandbox=lint_sandbox, rule_id="sample-error"
    )


@pytest.fixture(params=["post-edit", "stop"])
def hook_event(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _append_long_note_to_sample_warning(lint_sandbox: Path) -> None:
    """A 10 KB note with a newline, a tab, an escape and a bidi override in it."""
    rule = lint_sandbox / "lint" / "rules" / "sample-warning.yml"
    with rule.open("a", encoding="utf-8") as stream:
        stream.write('note: "Use\\n\\tlogging\\u001b\\u202e ' + "x" * 10_000 + '"\n')


@pytest.fixture
def _write_repeated_warning_target(lint_sandbox: Path) -> None:
    (lint_sandbox / "target.py").write_text("print(1); print(2)\n", encoding="utf-8")


@pytest.fixture(params=[True, False])
def _configure_project(request: pytest.FixtureRequest, lint_sandbox: Path) -> None:
    if not request.param:
        (lint_sandbox / ".rulepack.toml").unlink()


@pytest.fixture
def run_hook(tmp_path: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        *, repository: Path, event: str, notes: bool = False, **payload: object
    ) -> subprocess.CompletedProcess[str]:
        arguments = ["--notes"] if notes else []
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "hook", event, *arguments],
            cwd=tmp_path,
            input=json.dumps({"cwd": str(repository), **payload}),
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture
def _enable_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_TIMING_ENABLED", "true")


@pytest.fixture
def _unset_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RULEPACK_TIMING_ENABLED", raising=False)


@pytest.fixture
def bare_except_source() -> str:
    return "try:\n    value = 1\nexcept:\n    raise\n"


@pytest.fixture
def violating_target(lint_sandbox: Path, bare_except_source: str) -> Path:
    target = lint_sandbox / "target.py"
    target.write_text(bare_except_source, encoding="utf-8")
    return target


@pytest.fixture
def two_finding_target(lint_sandbox: Path, bare_except_source: str) -> Path:
    target = lint_sandbox / "target.py"
    target.write_text(bare_except_source + "print(1)\n", encoding="utf-8")
    return target


@pytest.fixture(params=["invalid/target.py", "target.txt"])
def unscanned_target(
    *, lint_sandbox: Path, bare_except_source: str, request: pytest.FixtureRequest
) -> Path:
    """A violating file that the sample config excludes or does not scan."""
    target = lint_sandbox / request.param
    target.write_text(bare_except_source, encoding="utf-8")
    return target


@pytest.fixture
def append_sandbox_config(lint_sandbox: Path) -> Callable[[str], None]:
    def append(content: str) -> None:
        with (lint_sandbox / ".rulepack.toml").open("a", encoding="utf-8") as stream:
            stream.write("\n" + content)

    return append


@pytest.fixture(params=["  *** Add File: target.py", "*** Add File: target.py  "])
def padded_add_header(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(params=[{"stop_hook_active": False}, {}])
def inactive_stop_flag(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


@pytest.fixture
def _fail_pre_commit_replacement(monkeypatch: pytest.MonkeyPatch) -> None:
    replace = Path.replace

    def fail_pre_commit(path: Path, target: Path) -> Path:
        if target.name == ".pre-commit-config.yaml":
            raise PermissionError("replacement denied")
        return replace(path, target)

    monkeypatch.setattr(Path, "replace", fail_pre_commit)


@pytest.fixture
def run_init(git_repository: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(*arguments: str, answer: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "init", *arguments],
            cwd=git_repository,
            input=answer,
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture(params=[(), ("--dry-run",)], ids=["write", "dry-run"])
def init_flags(request: pytest.FixtureRequest) -> tuple[str, ...]:
    return request.param


@pytest.fixture(params=["missing/core", "team/core"], ids=["requested", "configured"])
def requested_pack(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _write_pack_config(requested_pack: str, write_config: Callable[..., Path]) -> None:
    if requested_pack == "team/core":
        write_config('packs = ["missing/core"]\n[sources.team]\npath = "."\n')


@pytest.fixture
def run_init_in_terminal(
    git_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., int]:
    """Runs init in-process, with `answers` typed into a stdin that is a terminal."""
    monkeypatch.chdir(git_repository)

    def run(*arguments: str, answers: str) -> int:
        monkeypatch.setattr(sys, "stdin", TerminalInput(answers))
        return init_cli.main(list(arguments))

    return run


@pytest.fixture(
    params=[
        ("default_stages: [pre-commit]\n", "has no top-level 'repos:' list"),
        ("repos:\n  - repo: a\nrepos:\n  - repo: b\n", "could not append"),
        ("repos:\n  [{repo: a},\n   {repo: b}]\n", "could not append"),
    ],
    ids=["no-repos", "repeated-repos", "multiline-flow-repos"],
)
def unusable_pre_commit(
    request: pytest.FixtureRequest, git_repository: Path
) -> UnusableConfig:
    content, message = request.param
    path = git_repository / ".pre-commit-config.yaml"
    path.write_text(content, encoding="utf-8")
    return UnusableConfig(path=path, content=content, message=message)


@pytest.fixture(
    params=[(".pre-commit-config.yaml", "--pre-commit"), ("pyproject.toml", "--poe")],
    ids=["pre-commit", "poe"],
)
def edited_file(request: pytest.FixtureRequest, git_repository: Path) -> EditedFile:
    name, option = request.param
    return EditedFile(path=git_repository / name, option=option)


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
def _declare_root_fixture(
    *,
    lint_sandbox: Path,
    sample_error_file: Path,
    declare_invalid_fixture: Callable[[str], None],
) -> None:
    """A fixture at the root that shares its name with a file under invalid/."""
    shutil.copy(sample_error_file, lint_sandbox / sample_error_file.name)
    declare_invalid_fixture(sample_error_file.name)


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


@pytest.fixture(
    params=[([], {"other"}), ([], {"team", "other"}), (["team"], set())],
    ids=["remove-one", "remove-all", "named-update"],
)
def update_case(request: pytest.FixtureRequest) -> tuple[list[str], set[str]]:
    return request.param


@pytest.fixture
def _lock_two_sources(
    *,
    consumer: Path,
    source_url: str,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    config = consumer / ".rulepack.toml"
    original = config.read_text()
    config.write_text(
        original + f'\n[sources.other]\ngit = "{source_url}"\nref = "main"\n'
    )
    pinned = run_rulepack("packs", "lock", working_directory=consumer)
    assert pinned.returncode == 0, pinned.stderr
    config.write_text(original)


@pytest.fixture
def _evict_cached_source(
    *,
    lock_text: str,  # pylint: disable=unused-argument  # lock populates the cache first
    cache_directory: Path,
    tmp_path: Path,
) -> None:
    cache_directory.rename(tmp_path / "evicted-cache")


@pytest.fixture
def _push_new_source_commit(
    *,
    tmp_path: Path,
    source_work: Path,
    lock_text: str,  # pylint: disable=unused-argument  # the lock pins the old head first
) -> None:
    (source_work / "notes.md").write_text("# Notes\n", encoding="utf-8")
    publish_source(source_work, tmp_path / "source.git")


@pytest.fixture
def _rewrite_source_history(
    *,
    tmp_path: Path,
    source_work: Path,
    lock_text: str,  # pylint: disable=unused-argument  # the lock pins the old head first
) -> None:
    """Force-push main to a new root commit, so no ref points at the locked one."""
    run_git(source_work, "checkout", "--quiet", "--orphan", "rewritten")
    run_git(source_work, "commit", "--quiet", "-m", "rewritten")
    run_git(source_work, "push", "--quiet", "--force", "origin", "rewritten:main")
    run_git(tmp_path / "source.git", "config", "pack.allowPackReuse", "false")


@pytest.fixture
def _write_tag_object_to_lock(
    *, locked_consumer: Path, lock_text: str, source_work: Path
) -> None:
    """Pin the id of a tag object, which is not the id of the commit it names."""
    run_git(source_work, "tag", "--annotate", "v1.0.0", "-m", "v1.0.0")
    run_git(source_work, "push", "--quiet", "origin", "v1.0.0")
    tag_object = run_git(source_work, "rev-parse", "v1.0.0").strip()
    (locked_consumer / "rulepack.lock").write_text(
        lock_text.replace(read_head_commit(source_work), tag_object), encoding="utf-8"
    )


@pytest.fixture(
    params=[["update"], ["update", "--dry-run"], ["upgrade"], ["upgrade", "--dry-run"]],
    ids=" ".join,
)
def pin_moving_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture(params=[["team"], ["--dry-run", "team"]], ids=" ".join)
def named_update_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def run_pin_moving_command(
    *,
    pin_moving_arguments: list[str],
    locked_consumer: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> Callable[[], subprocess.CompletedProcess[str]]:
    """Run a command that moves the pin, in a consumer locked to the current head."""

    def run() -> subprocess.CompletedProcess[str]:
        return run_rulepack(
            "packs", *pin_moving_arguments, working_directory=locked_consumer
        )

    return run


@pytest.fixture
def pin_manifest(
    *,
    locked_consumer: Path,
    lock_text: str,
    source_work: Path,
    publish_manifest: Callable[[str], str],
) -> Callable[[str], str]:
    """Publish `manifest` and lock its commit unchecked, as an older release could."""

    def pin(manifest: str) -> str:
        locked = read_head_commit(source_work)
        commit = publish_manifest(manifest)
        (locked_consumer / "rulepack.lock").write_text(
            lock_text.replace(locked, commit), encoding="utf-8"
        )
        return commit

    return pin


@pytest.fixture
def unbuildable_pin(
    pin_manifest: Callable[[str], str], unbuildable_pack: UnbuildablePack
) -> str:
    return pin_manifest(unbuildable_pack.manifest)


@pytest.fixture(params=["update", "upgrade"])
def pack_change_command(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture(
    params=[["add", "team/python-core"], ["lock"], ["update"]], ids=" ".join
)
def lock_command(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture
def _write_empty_lock(lock_file: Path) -> None:
    lock_file.write_text("[sources]\n", encoding="utf-8")


@pytest.fixture
def read_text_spy() -> MagicMock:
    return create_autospec(Path.read_text, side_effect=Path.read_text)


@pytest.fixture
def _install_read_text_spy(
    read_text_spy: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "read_text", read_text_spy)


@pytest.fixture(
    params=[["other/python-core"], ["team/python-core", "other/python-core"]],
    ids=["existing", "together"],
)
def colliding_references(request: pytest.FixtureRequest) -> list[str]:
    return request.param


@pytest.fixture(params=[".rulepack.toml", "rulepack.lock", "packs.toml"])
def toml_input(
    *, request: pytest.FixtureRequest, path_consumer: Path, source_work: Path
) -> Path:
    root = source_work if request.param == "packs.toml" else path_consumer
    return root / request.param


@pytest.fixture
def toml_field(toml_input: Path) -> str:
    """A top-level field of `toml_input` that must not be an integer."""
    return {
        ".rulepack.toml": "checks_dir",
        "rulepack.lock": "sources",
        "packs.toml": "private",
    }[toml_input.name]


@pytest.fixture
def _lock_aliased_sources(
    *,
    consumer: Path,
    source_url: str,
    source_work: Path,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    """Lock `team` and `alias` on main and `topic` on another branch of one URL."""
    run_git(source_work, "push", "--quiet", "origin", "HEAD:refs/heads/topic")
    append_git_sources(
        consumer=consumer, url=source_url, refs={"alias": "main", "topic": "topic"}
    )
    completed = run_rulepack("packs", "lock", working_directory=consumer)
    assert completed.returncode == 0, completed.stderr


@pytest.fixture
def _advance_aliased_branch(
    *,
    source_work: Path,
    _lock_aliased_sources: None,  # pylint: disable=unused-argument  # pins the old head
) -> None:
    (source_work / "notes.md").write_text("# Notes\n", encoding="utf-8")
    publish_source(source_work, source_work.with_suffix(".git"))


@pytest.fixture
def _trace_git_after_advancing_aliases(
    *,
    monkeypatch: pytest.MonkeyPatch,
    git_trace: Path,
    _advance_aliased_branch: None,  # pylint: disable=unused-argument  # untraced setup
) -> None:
    git_trace.write_text("", encoding="utf-8")
    monkeypatch.setenv("GIT_TRACE", str(git_trace))


@pytest.fixture(params=["on", "off", "yes", "no", "2024-01-01", "0o7"])
def unquoted_test_directory_name(request: pytest.FixtureRequest) -> str:
    return request.param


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


@pytest.fixture
def _clean_invalid_fixtures(lint_sandbox: Path) -> None:
    for path in (lint_sandbox / "invalid").rglob("*.py"):
        path.write_text("x = 1\n", encoding="utf-8")


@pytest.fixture
def _declare_missing_fixture(declare_invalid_fixture: Callable[[str], None]) -> None:
    declare_invalid_fixture("missing")


@pytest.fixture
def _write_sgconfig_without_tests_to_checks_dir(lint_sandbox: Path) -> None:
    (lint_sandbox / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )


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

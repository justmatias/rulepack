import io
import json
import logging
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from syrupy.assertion import SnapshotAssertion
from syrupy.matchers import path_type

from rulepack.adapters.cli import main
from tests.helpers.integration import run_git, write_broken_rule, write_user_rule
from tests.helpers.pure import INVERTED_SAMPLE_ERROR_TEST

from .helpers import RunCommand, RunScan


@pytest.fixture
def cli_snapshot(snapshot: SnapshotAssertion, tmp_path: Path) -> SnapshotAssertion:
    roots = sorted(
        {str(tmp_path), str(tmp_path.resolve()), tmp_path.as_posix()},
        key=len,
        reverse=True,
    )
    pattern = re.compile(
        "(" + "|".join(re.escape(root) for root in roots) + r")([^\s:\"'`]*)"
    )

    def scrub_tmp_paths(data: str, _: object) -> str:
        return pattern.sub(
            lambda match: "<TMP>" + match.group(2).replace("\\", "/"),
            data,
        )

    return snapshot.with_defaults(
        matcher=path_type(types=(str,), replacer=scrub_tmp_paths)
    )


@pytest.fixture
def repository_root() -> Path:
    return Path(__file__).resolve().parents[2]


@pytest.fixture
def lock_text(locked_consumer: Path) -> str:
    return (locked_consumer / "rulepack.lock").read_text(encoding="utf-8")


@pytest.fixture
def append_config(locked_consumer: Path) -> Callable[[str], None]:
    def append(text: str) -> None:
        config = locked_consumer / ".rulepack.toml"
        config.write_text(config.read_text(encoding="utf-8") + text, encoding="utf-8")

    return append


@pytest.fixture
def run_rulepack(
    *,
    repository_root: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> RunCommand:
    def run(
        *arguments: str,
        working_directory: Path = repository_root,
        stdout_encoding: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        cli_arguments = list(arguments)
        capsys.readouterr()
        root_logger = logging.getLogger()
        package_logger = logging.getLogger("rulepack")
        previous_level = root_logger.level
        previous_package_level = package_logger.level
        encoded_stdout: io.BytesIO | None = None
        try:
            with monkeypatch.context() as invocation:
                invocation.chdir(working_directory)
                invocation.setattr(root_logger, "handlers", [])
                if stdout_encoding is not None:
                    encoded_stdout = io.BytesIO()
                    stream = io.TextIOWrapper(encoded_stdout, encoding=stdout_encoding)
                    invocation.setattr(sys, "stdout", stream)
                return_code = main(cli_arguments)
                if stdout_encoding is not None:
                    sys.stdout.flush()
        finally:
            root_logger.setLevel(previous_level)
            package_logger.setLevel(previous_package_level)
        captured = capsys.readouterr()
        stdout = (
            encoded_stdout.getvalue().decode(stdout_encoding)
            if encoded_stdout is not None and stdout_encoding is not None
            else captured.out
        )
        return subprocess.CompletedProcess(
            cli_arguments, return_code, stdout, captured.err
        )

    return run


@pytest.fixture
def scan(run_rulepack: RunCommand) -> RunScan:
    def run(repository: Path, *arguments: str) -> tuple[int, dict[str, Any]]:
        completed = run_rulepack(
            "lint", "--json", *arguments, working_directory=repository
        )
        return completed.returncode, json.loads(completed.stdout)

    return run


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
        r"""scan.exclude = [
    "src/*.py", "**/generated.py", "/root.py", "vendor", "cache/",
    "/invalid/**", "/-bad.py", "/bad[[]1[]].py", '/cases\{a,b\}/',
]
""",
        encoding="utf-8",
    )
    for name in scan_paths:
        path = lint_sandbox / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("print(1)\n", encoding="utf-8")
    run_git(lint_sandbox, "add", "--", *scan_paths)


@pytest.fixture
def scan_mode_argument_sets(scan_paths: list[str]) -> list[tuple[str, ...]]:
    return [
        (),
        tuple(scan_paths),
        ("--changed", "--base-ref", "HEAD"),
    ]


@pytest.fixture
def scan_finding_paths() -> set[str]:
    return {
        "src/sub/bad.py",
        "sub/root.py",
        "adjacent.py",
        "bad1.py",
        "sub/cases{a,b}/bad.py",
    }


@pytest.fixture
def _write_broken_rule(lint_sandbox: Path) -> None:
    write_broken_rule(lint_sandbox)


@pytest.fixture
def sample_error_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "sample_error.py"


@pytest.fixture
def _commit_warning_on_origin_develop(
    lint_sandbox: Path, commit: Callable[..., None]
) -> None:
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "develop")
    (lint_sandbox / "target.py").write_text("print(1)\n", encoding="utf-8")
    commit(lint_sandbox)
    run_git(lint_sandbox, "update-ref", "refs/remotes/origin/develop", "HEAD")
    run_git(lint_sandbox, "checkout", "--quiet", "-b", "feature")


@pytest.fixture
def _write_personal_rule(user_home: Path) -> None:
    write_user_rule(user_home=user_home, rule_id="personal-error")


@pytest.fixture
def _feed_post_edit_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = json.dumps({"tool_input": {"file_path": "target.py"}})
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))


@pytest.fixture
def _feed_undecodable_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    stdin = io.TextIOWrapper(io.BytesIO(b"\xff"), encoding="utf-8")
    monkeypatch.setattr(sys, "stdin", stdin)


@pytest.fixture
def _raise_key_error_from_config(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        "rulepack.adapters.storage.FilesystemProjectStore.resolve_config",
        Mock(side_effect=KeyError("unexpected-bug")),
    )


@pytest.fixture
def _set_cp1252_terminal_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")


@pytest.fixture
def _select_non_ascii_pack(source_work: Path, path_consumer: Path) -> None:
    (source_work / "packs.toml").write_text(
        '[packs."日本"]\nchecks = ["sample-error"]\n', encoding="utf-8"
    )
    config = path_consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace("python-core", "日本"),
        encoding="utf-8",
    )


@pytest.fixture
def _commit_preexisting_violation(
    *,
    violating_target: Path,
    _write_violating_target: None,
    commit: Callable[..., None],
) -> None:
    commit(violating_target.parent, "preexisting violation")


@pytest.fixture
def _append_new_violation(
    *,
    _commit_preexisting_violation: None,
    violating_target: Path,
    bare_except_source: str,
) -> None:
    with violating_target.open("a", encoding="utf-8") as stream:
        stream.write("\n" + bare_except_source)


@pytest.fixture
def _commit_on_earlier_branch(lint_sandbox: Path, commit: Callable[..., None]) -> None:
    run_git(lint_sandbox, "checkout", "-b", "feature/earlier-work")
    (lint_sandbox / "earlier.py").write_text("print('old')\n", encoding="utf-8")
    commit(lint_sandbox, "earlier branch commit")


@pytest.fixture
def _write_uncommitted_print(lint_sandbox: Path) -> None:
    (lint_sandbox / "current.py").write_text("print('new')\n", encoding="utf-8")


@pytest.fixture
def _invert_source_examples(source_work: Path) -> None:
    (source_work / "lint" / "rule-tests" / "sample-error-test.yml").write_text(
        INVERTED_SAMPLE_ERROR_TEST, encoding="utf-8"
    )


@pytest.fixture(params=["pack", "personal"])
def shared_id_repository(request: pytest.FixtureRequest) -> Path:
    if request.param == "pack":
        request.getfixturevalue("_write_local_check_with_pack_id")
        return request.getfixturevalue("locked_consumer")
    request.getfixturevalue("_write_user_rules")
    return request.getfixturevalue("lint_sandbox")


@pytest.fixture
def _write_uncommitted_file(shared_id_repository: Path) -> None:
    (shared_id_repository / "edited.py").write_text("print(1)\n", encoding="utf-8")


@pytest.fixture
def repository_with_shared_id(shared_id_repository: Path) -> Path:
    return shared_id_repository


@pytest.fixture
def _set_instant_ast_grep_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_AST_GREP_TIMEOUT", "0.000001")

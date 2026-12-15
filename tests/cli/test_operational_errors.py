import io
import json
import subprocess
import sys
from pathlib import Path

import pytest

from rulepack import cli
from rulepack.config import ConfigError
from rulepack.engine import SarifWriteError, write_sarif_report
from rulepack.packs import fetch


def test_lint_exits_2_without_traceback_when_sarif_destination_is_a_directory(
    *,
    lint_sandbox: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    sarif_dir = tmp_path / "sarif-dir"
    sarif_dir.mkdir()
    monkeypatch.chdir(lint_sandbox)

    exit_code = cli.main(["lint", "--sarif", str(sarif_dir)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert str(sarif_dir) in caplog.text
    assert sarif_dir.is_dir()


def test_lint_exits_2_without_traceback_when_sarif_write_fails(
    *,
    lint_sandbox: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("file\n", encoding="utf-8")
    sarif_path = blocker / "report.sarif"
    monkeypatch.chdir(lint_sandbox)

    exit_code = cli.main(["lint", "--sarif", str(sarif_path)])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert str(sarif_path) in caplog.text
    assert blocker.read_text(encoding="utf-8") == "file\n"


def test_write_sarif_report_raises_sarif_write_error_when_parent_is_a_file(
    tmp_path: Path,
) -> None:
    blocker = tmp_path / "not-a-dir"
    blocker.write_text("file\n", encoding="utf-8")
    target = blocker / "report.sarif"

    with pytest.raises(SarifWriteError) as exc_info:
        write_sarif_report(target, "{}")

    assert str(target) in str(exc_info.value)


def test_lint_json_exits_2_with_empty_stdout_when_tool_launch_fails(
    *,
    lint_sandbox: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_launch(
        *args: object, **kwargs: object
    ) -> subprocess.CompletedProcess[str]:
        raise OSError(206, "The filename or extension is too long")

    monkeypatch.chdir(lint_sandbox)
    monkeypatch.setattr(subprocess, "run", fail_launch)

    exit_code = cli.main(["lint", "--json"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert "ast-grep" in caplog.text
    assert "too long" in caplog.text


def test_lint_changed_json_exits_2_with_empty_stdout_when_git_launch_fails(
    *,
    lint_sandbox: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_git(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise FileNotFoundError(2, "No such file or directory", "git")

    monkeypatch.chdir(lint_sandbox)
    monkeypatch.setattr(subprocess, "run", fail_git)

    exit_code = cli.main(["lint", "--changed", "--json"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert "git" in caplog.text


def test_packs_fetch_raises_config_error_when_git_launch_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_git(*args: object, **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        raise FileNotFoundError(2, "No such file or directory", "git")

    monkeypatch.setattr(subprocess, "run", fail_git)

    with pytest.raises(ConfigError, match="failed to run git ls-remote"):
        fetch.run_git("ls-remote", "https://example.invalid/repo.git", source="demo")


def test_init_exits_2_without_traceback_when_plan_write_raises_os_error(
    *,
    git_repository: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_write(plan: object) -> None:
        raise PermissionError(13, "Permission denied", ".rulepack.toml")

    monkeypatch.chdir(git_repository)
    monkeypatch.setattr("rulepack.cli.init.write_plan", fail_write)

    exit_code = cli.main(["init", "--yes"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert "Permission denied" in caplog.text


def test_dispatcher_exits_2_without_traceback_when_command_raises_os_error(
    *,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_config(argv: list[str] | None = None) -> int:
        raise PermissionError(13, "Permission denied", ".rulepack.toml")

    monkeypatch.setattr("rulepack.cli.config.main", fail_config)

    exit_code = cli.main(["config", "--json"])

    captured = capsys.readouterr()
    assert exit_code == 2
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert "Permission denied" in caplog.text


def test_dispatcher_propagates_error_when_command_raises_programming_bug(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_bug(argv: list[str] | None = None) -> int:
        raise KeyError("unexpected-bug")

    monkeypatch.setattr("rulepack.cli.config.main", fail_bug)

    with pytest.raises(KeyError, match="unexpected-bug"):
        cli.main(["config"])


def test_hook_stays_fail_open_when_operational_error_occurs(
    *,
    hook_operational_error: Exception,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail_findings(**kwargs: object) -> list[str]:
        raise hook_operational_error

    payload = json.dumps({"cwd": str(tmp_path), "tool_input": {"file_path": "a.py"}})
    monkeypatch.setattr(sys, "stdin", io.StringIO(payload))
    monkeypatch.setattr("rulepack.cli.hook.find_post_edit_findings", fail_findings)

    exit_code = cli.main(["hook", "post-edit"])

    captured = capsys.readouterr()
    assert exit_code == 0
    assert captured.out == ""
    assert "Traceback" not in captured.err
    assert "rulepack hook:" in caplog.text

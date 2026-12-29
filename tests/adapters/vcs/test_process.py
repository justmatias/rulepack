from pathlib import Path

from rulepack.adapters.vcs.git.process import run_git_process


def test_run_git_process_captures_stdout_when_command_succeeds(tmp_path: Path) -> None:
    completed = run_git_process("--version", cwd=tmp_path)

    assert completed.returncode == 0
    assert completed.stdout.startswith(b"git version ")


def test_run_git_process_sends_stdin_when_given(git_repository: Path) -> None:
    completed = run_git_process(
        "hash-object", "--stdin", cwd=git_repository, stdin=b"hello\n"
    )

    assert completed.stdout.strip() == b"ce013625030ba8dba906f756967f9e9ca394464a"

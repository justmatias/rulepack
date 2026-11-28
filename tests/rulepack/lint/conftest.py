import json
from pathlib import Path

import pytest

from tests.rulepack.helpers import init_git_repository, run_git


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


@pytest.fixture
def bare_except_file(sample_repository: Path) -> Path:
    return sample_repository / "invalid" / "error-handling" / "bare_except.py"


@pytest.fixture
def manual_init_file(sample_repository: Path) -> Path:
    """Breaks no-manual-init-boilerplate, a warning the full scan tolerates."""
    return sample_repository / "invalid" / "python-models" / "manual_init.py"


@pytest.fixture
def run_lint(run_rulepack, lint_sandbox: Path):
    def run(*arguments: str) -> tuple[int, dict]:
        completed = run_rulepack(
            "lint", "--json", *arguments, working_directory=lint_sandbox
        )
        return completed.returncode, json.loads(completed.stdout)

    return run

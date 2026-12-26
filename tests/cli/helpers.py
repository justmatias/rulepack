import subprocess
import sys
from pathlib import Path


def write_broken_rule(repository: Path) -> None:
    """Add a rule file that ast-grep cannot parse to the repo's checks."""
    (repository / "lint" / "rules" / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )


def assert_operational_error(
    result: subprocess.CompletedProcess[str], detail: str
) -> None:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert detail in result.stderr


def run_python(
    *, script: str, cwd: Path | None = None, stdin: str | None = None
) -> list[str]:
    """Run `script` in a new interpreter and return its stdout lines."""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=cwd,
        input=stdin,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert completed.returncode == 0, completed.stderr
    return completed.stdout.splitlines()

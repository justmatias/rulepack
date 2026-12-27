import subprocess
from pathlib import Path


def write_broken_rule(repository: Path) -> None:
    """Add a rule file that ast-grep cannot parse to the repo's checks."""
    (repository / "lint" / "rules" / "broken.yml").write_text(
        "id: broken\nlanguage: Python\nmessage: No rule\n", encoding="utf-8"
    )


def unshare_local_rule_id(repository: Path) -> None:
    """Give the repo rule that shares the sample-error ID a unique ID."""
    rules = sorted((repository / "lint" / "rules").glob("*.yml"))
    shared = [
        rule
        for rule in rules
        if "id: sample-error\n" in rule.read_text(encoding="utf-8")
    ]
    assert len(shared) == 1, [rule.name for rule in shared]
    rule = shared[0]
    before = rule.read_text(encoding="utf-8")
    after = before.replace("id: sample-error", "id: local-only", 1)
    assert after != before
    rule.write_text(after, encoding="utf-8")


def assert_operational_error(
    result: subprocess.CompletedProcess[str], detail: str
) -> None:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert detail in result.stderr

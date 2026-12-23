import subprocess
from pathlib import Path


def write_user_rule(
    *,
    user_home: Path,
    lint_sandbox: Path,
    rule_id: str,
    severity: str = "error",
) -> None:
    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    sample = (lint_sandbox / "lint" / "rules" / "sample-error.yml").read_text(
        encoding="utf-8"
    )
    lines = []
    for line in sample.splitlines():
        if line.startswith("message:"):
            lines.append("message: Personal rule finding")
        elif line.startswith("severity:"):
            lines.append(f"severity: {severity}")
        else:
            lines.append(line)
    rule = "\n".join(lines)
    (rules / f"{rule_id}.yml").write_text(
        rule.replace("id: sample-error", f"id: {rule_id}"), encoding="utf-8"
    )


def assert_operational_error(
    result: subprocess.CompletedProcess[str], detail: str
) -> None:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert detail in result.stderr

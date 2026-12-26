import subprocess
from pathlib import Path

from pydantic import BaseModel, Field


class SharedRuleIdCase(BaseModel):
    """A repository with a local rule that shares a pack or personal rule ID."""

    repository: Path = Field(description="The project folder.")
    local_rule: Path = Field(description="The local rule file with the shared ID.")
    lint_arguments: tuple[str, ...] = Field(
        description="Extra lint flags that load the rival rule."
    )


def unshare_local_rule_id(case: SharedRuleIdCase) -> None:
    """Give the local rule an ID that no pack or personal rule shares."""
    before = case.local_rule.read_text(encoding="utf-8")
    after = before.replace("id: sample-error", "id: local-only")
    assert after != before
    case.local_rule.write_text(after, encoding="utf-8")


def assert_operational_error(
    result: subprocess.CompletedProcess[str], detail: str
) -> None:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert detail in result.stderr

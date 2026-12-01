from pathlib import Path
from subprocess import CompletedProcess
from typing import Protocol


class RunHook(Protocol):
    def __call__(
        self, repository: Path, event: str, **payload: object
    ) -> CompletedProcess[str]: ...


class RunRulepack(Protocol):
    def __call__(
        self, command: str, *arguments: str, working_directory: Path
    ) -> CompletedProcess[str]: ...


def write_user_rule(user_home: Path, lint_sandbox: Path, rule_id: str) -> None:
    rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    rules.mkdir(parents=True, exist_ok=True)
    sample = (lint_sandbox / "lint" / "rules" / "sample-error.yml").read_text(
        encoding="utf-8"
    )
    rule = "\n".join(
        "message: Personal rule finding" if line.startswith("message:") else line
        for line in sample.splitlines()
    )
    (rules / f"{rule_id}.yml").write_text(
        rule.replace("id: sample-error", f"id: {rule_id}"), encoding="utf-8"
    )

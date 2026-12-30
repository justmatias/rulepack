import json
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from pkgutil import iter_modules
from typing import Any

from pydantic import TypeAdapter

from rulepack.adapters import cli
from rulepack.adapters.cli import StepReport
from rulepack.core.models.lint import Finding
from tests.helpers.integration import run_git

type RunCommand = Callable[..., subprocess.CompletedProcess[str]]


@dataclass(frozen=True)
class CliProject:
    root: Path
    run_rulepack: RunCommand

    def read_text(self, relative: str) -> str:
        return (self.root / relative).read_text(encoding="utf-8")

    def read_bytes(self, relative: str) -> bytes:
        return (self.root / relative).read_bytes()

    def read_files(self, *names: str) -> list[bytes]:
        return [self.read_bytes(name) for name in names]

    def write_text(self, relative: str, content: str) -> Path:
        target = self.root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def write_rule(self, content: str, name: str = "sample.yml") -> Path:
        return self.write_text(f"lint/rules/{name}", content)

    def append_text(self, relative: str, content: str) -> None:
        self.write_text(relative, self.read_text(relative) + content)

    def replace_text(self, *, relative: str, old: str, new: str) -> None:
        text = self.read_text(relative)
        assert old in text, f"{old!r} not found in {relative}"
        self.write_text(relative, text.replace(old, new))

    def commit(self, message: str = "change") -> None:
        run_git(self.root, "add", "--all")
        run_git(self.root, "commit", "--quiet", "-m", message)

    def run(
        self, *arguments: str, stdout_encoding: str | None = None
    ) -> subprocess.CompletedProcess[str]:
        return self.run_rulepack(
            *arguments,
            working_directory=self.root,
            stdout_encoding=stdout_encoding,
        )

    def run_json(self, *arguments: str) -> tuple[int, dict[str, Any]]:
        completed = self.run(*arguments)
        assert "Traceback" not in completed.stderr
        return completed.returncode, json.loads(completed.stdout)

    def lint(self, *arguments: str) -> tuple[int, dict[str, Any]]:
        return self.run_json("lint", "--json", *arguments)


def command_module_names() -> list[str]:
    assert cli.__file__ is not None
    names = sorted(
        module.name
        for module in iter_modules([str(Path(cli.__file__).parent / "commands")])
    )
    assert names
    return names


def parse_findings(step: object) -> list[Finding]:
    report = StepReport.model_validate(step)
    return TypeAdapter(list[Finding]).validate_python(report.findings)


def assert_operational_error(
    result: subprocess.CompletedProcess[str], detail: str
) -> None:
    assert result.returncode == 2
    assert result.stdout == ""
    assert "Traceback" not in result.stderr
    assert detail in result.stderr

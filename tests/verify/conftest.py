import subprocess
from pathlib import Path

import pytest


@pytest.fixture
def _nest_rule_test_folders(source_work: Path) -> None:
    """Move one rule test into a test folder that sits inside another."""
    checks = source_work / "lint"
    nested = checks / "rule-tests" / "nested"
    nested.mkdir()
    (checks / "rule-tests" / "sample-error-test.yml").rename(
        nested / "sample-error-test.yml"
    )
    (checks / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\ntestConfigs:\n"
        "  - testDir: rule-tests\n  - testDir: rule-tests/nested\n",
        encoding="utf-8",
    )


@pytest.fixture
def _stub_silent_rule_test_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    completed = subprocess.CompletedProcess(["ast-grep"], 3221225781, "", "")
    monkeypatch.setattr("rulepack.engine.rule_tests.run_tool", lambda **_: completed)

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

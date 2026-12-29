from collections.abc import Callable
from pathlib import Path

import pytest

from tests.cli.helpers import RunCommand
from tests.helpers.integration import point_origin_head_at

from .helpers import QUIET


@pytest.mark.usefixtures("_commit_warning_on_origin_develop")
def test_stop_reports_an_uncommitted_edit_when_it_restores_the_base_branch(
    *,
    lint_sandbox: Path,
    violating_target: Path,
    run_hook: RunCommand,
    commit: Callable[..., None],
) -> None:
    point_origin_head_at(lint_sandbox, "develop")
    warning_source = violating_target.read_text(encoding="utf-8")
    violating_target.write_text("value = 1\n", encoding="utf-8")
    commit(lint_sandbox, "fix warning on feature")
    before = run_hook(repository=lint_sandbox, event="stop", session_id="one")
    violating_target.write_text(warning_source, encoding="utf-8")

    result = run_hook(repository=lint_sandbox, event="stop", session_id="one")

    assert (before.returncode, before.stdout, before.stderr) == QUIET
    assert result.returncode == 2
    assert "sample-warning" in result.stderr

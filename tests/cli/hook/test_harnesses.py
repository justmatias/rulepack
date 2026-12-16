import subprocess
from collections.abc import Callable
from pathlib import Path

from .helpers import QUIET, HarnessPayloads, read_gemini_context


def test_edit_and_stop_share_history_when_session_matches(
    *,
    violating_target: Path,
    lint_sandbox: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
    harness_payloads: HarnessPayloads,
) -> None:
    edit, stop, retry = harness_payloads
    first = run_hook(
        repository=lint_sandbox, event="post-edit", min_severity="hint", **edit
    )
    if edit["hook_event_name"] == "AfterTool":
        assert "sample-error" in read_gemini_context(first)
    else:
        assert first.returncode == 2
        assert "sample-error" in first.stderr
    repeated = run_hook(repository=lint_sandbox, event="stop", **stop)
    assert (repeated.returncode, repeated.stdout, repeated.stderr) == QUIET
    violating_target.write_text(
        violating_target.read_text(encoding="utf-8") * 2, encoding="utf-8"
    )
    continued = run_hook(repository=lint_sandbox, event="stop", **stop, **retry)
    assert (continued.returncode, continued.stdout, continued.stderr) == QUIET
    fresh = run_hook(repository=lint_sandbox, event="stop", **stop)
    assert fresh.returncode == 2
    assert "sample-error" in fresh.stderr

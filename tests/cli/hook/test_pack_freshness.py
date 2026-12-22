import subprocess
from collections.abc import Callable
from pathlib import Path


def test_post_edit_uses_updated_local_pack_when_pack_changes(
    *,
    path_consumer: Path,
    source_work: Path,
    run_hook: Callable[..., subprocess.CompletedProcess[str]],
) -> None:
    def run_hook_in_consumer() -> subprocess.CompletedProcess[str]:
        return run_hook(
            repository=path_consumer,
            event="post-edit",
            tool_input={"file_path": "target.py"},
        )

    initial = run_hook_in_consumer()
    assert initial.returncode == 2
    assert "Sample error check" in initial.stderr

    rule = source_work / "lint" / "rules" / "sample-error.yml"
    rule.write_text(
        rule.read_text(encoding="utf-8").replace(
            "Sample error check", "Refreshed pack check"
        ),
        encoding="utf-8",
    )
    refreshed = run_hook_in_consumer()

    assert refreshed.returncode == 2
    assert "Refreshed pack check" in refreshed.stderr
    assert "Sample error check" not in refreshed.stderr

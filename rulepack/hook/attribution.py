import subprocess
from pathlib import Path

from rulepack.lint import LintError, StepResult, read_changed_lines


def omit_preexisting_findings[Scan: StepResult](
    *, scan: Scan, root: Path, files: set[str]
) -> Scan:
    """Keep the findings on uncommitted changes, or all of them when Git can't say."""
    try:
        changed = read_changed_lines(root=root, files=files)
    except (LintError, subprocess.TimeoutExpired):
        return scan
    return changed.keep_touched(scan, root=root)

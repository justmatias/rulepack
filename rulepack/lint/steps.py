import os
from pathlib import Path

from .models import LintRun


def describe_missing_local_checks(run: LintRun) -> str:
    relative = os.path.relpath(run.config.values.checks_dir, run.config.root)
    return f"no local checks in {Path(relative).as_posix()}/"

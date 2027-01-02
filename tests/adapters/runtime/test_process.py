import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from rulepack.adapters.runtime import run_process
from rulepack.core.shared import apply_deadline


def test_run_process_sends_stdin_when_given() -> None:
    script = "import sys; print(sys.stdin.read().upper())"

    completed = run_process(command=[sys.executable, "-c", script], stdin=b"hello")

    assert completed.stdout.strip() == b"HELLO"


def test_run_process_names_the_limit_when_the_command_outlives_it() -> None:
    script = "import time; time.sleep(60)"

    with pytest.raises(TimeoutError, match=r"^timed out after 0\.05s$"):
        run_process(command=[sys.executable, "-c", script], timeout=0.05)


def test_run_process_does_not_start_the_command_when_no_time_is_left(
    tmp_path: Path, frozen_clock: Callable[[], float]
) -> None:
    script = "from pathlib import Path; Path('started').touch()"

    with (
        apply_deadline(frozen_clock(), clock=frozen_clock),
        pytest.raises(TimeoutError, match=r"^timed out before it started$"),
    ):
        run_process(command=[sys.executable, "-c", script], cwd=tmp_path, timeout=60)

    assert not (tmp_path / "started").exists()

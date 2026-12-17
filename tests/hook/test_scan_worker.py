import subprocess
import sys
from pathlib import Path


def test_scan_worker_stays_idle_when_imported(tmp_path: Path) -> None:
    completed = subprocess.run(
        [sys.executable, "-P", "-c", "import rulepack.hook.scan_worker; print(123)"],
        cwd=tmp_path,
        capture_output=True,
        check=True,
    )

    assert completed.stdout.strip() == b"123"
    assert completed.stderr == b""

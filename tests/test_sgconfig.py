import subprocess
import sys


def test_sgconfig_imports_when_pyyaml_has_no_libyaml() -> None:
    script = "import sys; sys.modules['yaml._yaml'] = None; import rulepack.sgconfig"

    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )

    assert completed.returncode == 0, completed.stderr

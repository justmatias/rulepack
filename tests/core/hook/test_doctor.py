from pathlib import Path

import pytest

from rulepack.core.hook import diagnose_hooks
from rulepack.core.ports import HookSetupPorts


@pytest.mark.usefixtures("_write_stop_hook_settings")
def test_doctor_fails_a_registration_when_its_executable_is_not_available(
    tmp_path: Path, hook_setup_ports: HookSetupPorts
) -> None:
    checks = diagnose_hooks(
        directory=tmp_path, home=tmp_path / "home", ports=hook_setup_ports
    )

    [check] = [
        check for check in checks if check.subject.endswith("settings.json Stop")
    ]
    assert check.status == "fail"
    assert "is not on this shell's PATH" in check.message

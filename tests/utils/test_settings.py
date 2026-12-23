import pytest

from rulepack.utils.settings import RuntimeSettings


@pytest.mark.usefixtures("_set_git_timeout")
def test_runtime_settings_reads_git_timeout_when_env_is_set() -> None:
    assert pytest.approx(12.5) == RuntimeSettings().RULEPACK_GIT_TIMEOUT

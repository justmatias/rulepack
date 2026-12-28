import pytest

from rulepack.utils import SettingsError, load_settings


@pytest.mark.usefixtures("_set_git_timeout")
def test_load_settings_reads_git_timeout_when_env_is_set() -> None:
    assert pytest.approx(12.5) == load_settings().RULEPACK_GIT_TIMEOUT


@pytest.mark.usefixtures("_set_invalid_git_timeout")
def test_load_settings_names_the_variable_when_its_value_is_invalid() -> None:
    with pytest.raises(SettingsError, match=r"^RULEPACK_GIT_TIMEOUT: "):
        load_settings()

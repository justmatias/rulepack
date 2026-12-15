import pytest


@pytest.fixture(params=[["--help"], ["version", "--help"]])
def help_arguments(request: pytest.FixtureRequest) -> list[str]:
    return request.param

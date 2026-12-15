import pytest


@pytest.fixture(
    params=['my"checks', "règles", "back\\slash"],
    ids=["quote", "unicode", "backslash"],
)
def escaped_checks_dir(request: pytest.FixtureRequest) -> str:
    """A folder name that a TOML basic string must escape or keep as Unicode."""
    return request.param

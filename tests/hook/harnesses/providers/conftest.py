import pytest


@pytest.fixture(
    params=[
        {"error": "write failed"},
        {"result": None},
        {"toolCall": {"name": "read_file", "args": {"Path": "sample.py"}}},
        {"toolCall": None},
        {"toolCall": {"name": "write_file", "args": {"Path": 42}}},
    ]
)
def ignored_edit(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


@pytest.fixture(params=[{"hookEventName": "Stop"}, {"hookEventName": "PostInvocation"}])
def invalid_stop(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param

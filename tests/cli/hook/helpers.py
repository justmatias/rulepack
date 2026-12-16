import subprocess

from pydantic import TypeAdapter

QUIET = (0, "", "")


def read_cursor_message(result: subprocess.CompletedProcess[str], field: str) -> str:
    assert result.returncode == 0
    response = TypeAdapter(dict[str, str]).validate_json(result.stdout)
    message = response[field]
    assert response == {field: message}
    return message


type HarnessPayloads = tuple[dict[str, object], dict[str, object], dict[str, object]]

import subprocess

from pydantic import TypeAdapter

QUIET = (0, "", "")


def read_gemini_context(result: subprocess.CompletedProcess[str]) -> str:
    assert result.returncode == 0
    response = TypeAdapter(dict[str, dict[str, str]]).validate_json(result.stdout)
    context = response["hookSpecificOutput"]["additionalContext"]
    assert response == {"hookSpecificOutput": {"additionalContext": context}}
    return context


type HarnessPayloads = tuple[dict[str, object], dict[str, object], dict[str, object]]

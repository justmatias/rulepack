import subprocess

from rulepack.engine import INVALID_STREAM_MESSAGE, EngineError, parse_json_stream


def test_json_stream_names_the_field_when_a_match_is_missing_one(
    stream_match_missing_a_field: tuple[subprocess.CompletedProcess[str], str],
) -> None:
    completed, missing_field = stream_match_missing_a_field

    assert parse_json_stream(completed) == EngineError(
        messages=[f"{INVALID_STREAM_MESSAGE}: {missing_field}: Field required"]
    )

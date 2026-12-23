import subprocess
from collections.abc import Callable
from pathlib import Path

from rulepack.engine import AstGrepScan, EngineError
from rulepack.engine.findings import INVALID_STREAM_MESSAGE


def test_json_stream_names_the_field_when_a_match_is_missing_one(
    *,
    patch_batched_run: Callable[..., list[list[str]]],
    stream_match_missing_a_field: tuple[subprocess.CompletedProcess[str], str],
    tmp_path: Path,
) -> None:
    completed, missing_field = stream_match_missing_a_field
    patch_batched_run(completed)

    result = AstGrepScan(
        root=tmp_path, sgconfig=tmp_path / "sgconfig.yml", files=["a.py"]
    ).run_json()

    assert result.outcome == EngineError(
        messages=[f"{INVALID_STREAM_MESSAGE}: {missing_field}: Field required"]
    )

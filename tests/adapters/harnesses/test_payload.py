import json
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings

from rulepack.adapters.harnesses import HookPayload, select_harness
from rulepack.core.models.hook import PostEditInput

from .helpers import GeneratedPatch, generate_patches


@pytest.mark.usefixtures("_change_to_current_directory")
@pytest.mark.parametrize(
    ("roots", "file_path", "expected"),
    [
        pytest.param(
            ["first", "second"], "second/target.py", "second", id="root-holds-file"
        ),
        pytest.param(["first"], "target.py", "current", id="no-root-holds-file"),
        pytest.param([], None, "current", id="empty-payload"),
    ],
)
def test_directory_is_a_root_or_the_current_one_when_cwd_is_absent(
    *,
    roots: list[str],
    file_path: str | None,
    expected: str,
    tmp_path: Path,
) -> None:
    payload = HookPayload(
        workspace_roots=[tmp_path / root for root in roots],
        file_path=tmp_path / file_path if file_path else None,
    )

    assert payload.resolve_directory() == (tmp_path / expected).resolve()


@pytest.mark.property
# Generating the first patch can trip this health check on a loaded worker.
@settings(suppress_health_check=[HealthCheck.too_slow])
@given(patch=generate_patches())
def test_edited_paths_are_the_added_and_updated_files_when_any_patch_applies(
    patch: GeneratedPatch,
) -> None:
    payload = HookPayload.model_validate({
        "tool_name": "apply_patch",
        "tool_input": {"command": patch.text},
    })
    directory = Path.cwd()

    edited = payload.list_edited_paths(directory)

    assert edited == [(directory / path).resolve() for path in patch.edited_paths]


@pytest.mark.parametrize(
    ("signals", "continuation"),
    [
        pytest.param({}, False, id="no-signal"),
        pytest.param({"stop_hook_active": True}, True, id="stop-hook-active"),
        pytest.param({"loop_count": 1}, True, id="loop-count"),
    ],
)
def test_stop_is_a_continuation_when_a_signal_is_active(
    *, signals: dict[str, object], continuation: bool
) -> None:
    assert HookPayload.model_validate(signals).is_stop_continuation() is continuation


def test_reads_edited_path_when_payload_has_unknown_fields(tmp_path: Path) -> None:
    data = {
        "cwd": str(tmp_path),
        "added_by_agent": True,
        "tool_input": {"file_path": str(tmp_path / "a.py"), "added_by_agent": True},
    }

    request = select_harness(json.dumps(data), "post-edit").request

    assert isinstance(request, PostEditInput)
    assert request.paths == [(tmp_path / "a.py").resolve()]

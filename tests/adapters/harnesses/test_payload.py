import json
from pathlib import Path

import pytest
from hypothesis import given

from rulepack.adapters.harnesses import HookPayload, select_harness
from rulepack.core.models.hook import PostEditInput

from .helpers import GeneratedPatch, generate_patches


def test_directory_is_the_root_that_holds_the_file_when_there_are_several_roots(
    tmp_path: Path,
) -> None:
    payload = HookPayload(
        workspace_roots=[tmp_path / "first", tmp_path / "second"],
        file_path=tmp_path / "second" / "target.py",
    )

    assert payload.resolve_directory() == (tmp_path / "second").resolve()


def test_directory_is_the_current_one_when_no_root_holds_the_file(
    tmp_path: Path, current_directory: Path
) -> None:
    payload = HookPayload(
        workspace_roots=[tmp_path / "first"], file_path=tmp_path / "target.py"
    )

    assert payload.resolve_directory() == current_directory


def test_directory_is_the_current_one_when_the_payload_is_empty(
    current_directory: Path,
) -> None:
    assert HookPayload().resolve_directory() == current_directory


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
    "non_continuation_payload",
    [
        {},
        {"stop_hook_active": False},
        {"loop_count": 0},
        {"stop_hook_active": False, "loop_count": 0},
    ],
)
def test_stop_continuation_is_false_when_signals_are_absent_or_inactive(
    non_continuation_payload: dict[str, object],
) -> None:
    payload = HookPayload.model_validate(non_continuation_payload)

    assert not payload.is_stop_continuation()


@pytest.mark.parametrize(
    "continuation_payload",
    [
        {"stop_hook_active": True},
        {"loop_count": 1},
        {"stop_hook_active": False, "loop_count": 2},
    ],
)
def test_stop_continuation_is_true_when_a_continuation_signal_is_active(
    continuation_payload: dict[str, object],
) -> None:
    payload = HookPayload.model_validate(continuation_payload)

    assert payload.is_stop_continuation()


def test_reads_edited_path_when_payload_has_unknown_fields(tmp_path: Path) -> None:
    data = {
        "cwd": str(tmp_path),
        "added_by_agent": True,
        "tool_input": {"file_path": str(tmp_path / "a.py"), "added_by_agent": True},
    }

    request = select_harness(json.dumps(data), "post-edit").request

    assert isinstance(request, PostEditInput)
    assert request.paths == [(tmp_path / "a.py").resolve()]

import json
from pathlib import Path

import pytest
from hypothesis import given
from pydantic import ValidationError

from rulepack.hook.harnesses import HookPayload, select_harness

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


def test_stop_continuation_is_false_when_signals_are_absent_or_inactive(
    non_continuation_payload: dict[str, object],
) -> None:
    payload = HookPayload.model_validate(non_continuation_payload)

    assert not payload.is_stop_continuation()


def test_stop_continuation_is_true_when_a_continuation_signal_is_active(
    continuation_payload: dict[str, object],
) -> None:
    payload = HookPayload.model_validate(continuation_payload)

    assert payload.is_stop_continuation()


def test_skips_scan_when_edit_cannot_be_reported(
    tmp_path: Path, ignored_edit: dict[str, object]
) -> None:
    data = {
        "hookEventName": "PostToolUse",
        "cwd": str(tmp_path),
        "toolCall": {"name": "edit_file", "args": {"Path": "sample.py"}},
        "result": "ok",
        **ignored_edit,
    }
    assert select_harness(json.dumps(data), "post-edit").normalize().paths == []


def test_selects_matching_workspace_when_edit_is_absolute(tmp_path: Path) -> None:
    target = tmp_path / "second" / "sample.py"
    data = {
        "hookEventName": "PostToolUse",
        "workspacePaths": [str(tmp_path / "first"), str(target.parent)],
        "toolCall": {"name": "write_file", "args": {"Path": str(target)}},
        "result": "",
    }
    request = select_harness(json.dumps(data), "post-edit").normalize()
    assert request.directory == target.parent
    assert request.paths == [target]


def test_stop_uses_first_workspace_when_cwd_is_absent(tmp_path: Path) -> None:
    data = {"hookEventName": "Stop", "workspacePaths": [str(tmp_path)]}
    assert select_harness(json.dumps(data), "stop").normalize().directory == tmp_path


def test_rejects_stop_when_workspace_or_event_is_invalid(
    invalid_stop: dict[str, object],
) -> None:
    with pytest.raises(ValueError, match="Antigravity"):
        select_harness(json.dumps(invalid_stop), "stop")


def test_rejects_payload_when_antigravity_continuation_is_a_string() -> None:
    with pytest.raises(ValidationError):
        select_harness(
            '{"hookEventName":"Stop","cwd":".","continuationActive":"false"}', "stop"
        )


def test_reads_edited_path_when_payload_has_unknown_fields(tmp_path: Path) -> None:
    data = {
        "cwd": str(tmp_path),
        "added_by_agent": True,
        "tool_input": {"file_path": str(tmp_path / "a.py"), "added_by_agent": True},
    }

    request = select_harness(json.dumps(data), "post-edit").normalize()

    assert request.paths == [(tmp_path / "a.py").resolve()]

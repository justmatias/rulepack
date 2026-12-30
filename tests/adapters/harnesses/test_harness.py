import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from rulepack.adapters.harnesses import select_harness
from rulepack.core.models.hook import PostEditInput


@pytest.mark.parametrize(
    "ignored_edit",
    [
        {"error": "write failed"},
        {"result": None},
        {"toolCall": {"name": "read_file", "args": {"Path": "sample.py"}}},
        {"toolCall": None},
        {"toolCall": {"name": "write_file", "args": {"Path": 42}}},
    ],
)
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
    request = select_harness(json.dumps(data), "post-edit").request
    assert isinstance(request, PostEditInput)
    assert request.paths == []


def test_selects_matching_workspace_when_edit_is_absolute(tmp_path: Path) -> None:
    target = tmp_path / "second" / "sample.py"
    data = {
        "hookEventName": "PostToolUse",
        "workspacePaths": [str(tmp_path / "first"), str(target.parent)],
        "toolCall": {"name": "write_file", "args": {"Path": str(target)}},
        "result": "",
    }
    request = select_harness(json.dumps(data), "post-edit").request
    assert isinstance(request, PostEditInput)
    assert request.directory == target.parent
    assert request.paths == [target]


def test_selects_matching_workspace_when_the_workspace_is_a_symlink(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    link = tmp_path / "link"
    try:
        link.symlink_to(project, target_is_directory=True)
    except OSError:
        pytest.skip(reason="this system cannot create symlinks")
    data = {
        "hookEventName": "PostToolUse",
        "workspacePaths": [str(tmp_path / "first"), str(link)],
        "toolCall": {"name": "write_file", "args": {"Path": str(project / "a.py")}},
        "result": "",
    }

    request = select_harness(json.dumps(data), "post-edit").request

    assert request.directory == project.resolve()


def test_stop_uses_first_workspace_when_cwd_is_absent(tmp_path: Path) -> None:
    data = {"hookEventName": "Stop", "workspacePaths": [str(tmp_path)]}
    assert select_harness(json.dumps(data), "stop").request.directory == tmp_path


@pytest.mark.parametrize(
    ("invalid_stop", "message"),
    [
        pytest.param(
            {"hookEventName": "Stop"},
            "Missing Antigravity workspace",
            id="no-workspace",
        ),
        pytest.param(
            {"hookEventName": "PostInvocation"},
            "Unexpected Antigravity hook event",
            id="other-event",
        ),
    ],
)
def test_rejects_stop_when_workspace_or_event_is_invalid(
    *, invalid_stop: dict[str, object], message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        select_harness(json.dumps(invalid_stop), "stop")


def test_rejects_payload_when_antigravity_continuation_is_a_string() -> None:
    with pytest.raises(ValidationError):
        select_harness(
            '{"hookEventName":"Stop","cwd":".","continuationActive":"false"}', "stop"
        )

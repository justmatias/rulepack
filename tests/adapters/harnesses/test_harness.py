import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from rulepack.adapters.harnesses import (
    Antigravity,
    Cursor,
    HookPayload,
    select_harness,
)
from rulepack.core.models.hook import HookResult, PostEditInput, StopInput
from tests.helpers.integration import symlink_or_skip

from .helpers import antigravity_event


@pytest.mark.parametrize(
    "ignored_edit",
    [
        pytest.param({"error": "write failed"}, id="error"),
        pytest.param({"result": None}, id="missing-result"),
        pytest.param(
            {"toolCall": {"name": "read_file", "args": {"Path": "sample.py"}}},
            id="other-tool",
        ),
        pytest.param({"toolCall": None}, id="missing-tool"),
        pytest.param(
            {"toolCall": {"name": "write_file", "args": {"Path": 42}}},
            id="non-string-path",
        ),
    ],
)
def test_skips_scan_when_edit_cannot_be_reported(
    tmp_path: Path, ignored_edit: dict[str, object]
) -> None:
    data = {
        "cwd": str(tmp_path),
        "toolCall": {"name": "edit_file", "args": {"Path": "sample.py"}},
        "result": "ok",
        **ignored_edit,
    }
    request = select_harness(antigravity_event(payload=data), "post-edit").request
    assert isinstance(request, PostEditInput)
    assert request.paths == []


def test_selects_matching_workspace_when_edit_is_absolute(tmp_path: Path) -> None:
    target = tmp_path / "second" / "sample.py"
    data = {
        "workspacePaths": [str(tmp_path / "first"), str(target.parent)],
        "toolCall": {"name": "write_file", "args": {"Path": str(target)}},
        "result": "",
    }
    request = select_harness(antigravity_event(payload=data), "post-edit").request
    assert isinstance(request, PostEditInput)
    assert request.directory == target.parent
    assert request.paths == [target]


def test_selects_matching_workspace_when_the_workspace_is_a_symlink(
    tmp_path: Path,
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    link = tmp_path / "link"
    symlink_or_skip(link=link, target=project, target_is_directory=True)
    data = {
        "workspacePaths": [str(tmp_path / "first"), str(link)],
        "toolCall": {"name": "write_file", "args": {"Path": str(project / "a.py")}},
        "result": "",
    }

    request = select_harness(antigravity_event(payload=data), "post-edit").request

    assert request.directory == project.resolve()


def test_stop_uses_first_workspace_when_cwd_is_absent(tmp_path: Path) -> None:
    raw = antigravity_event(event="Stop", workspacePaths=[str(tmp_path)])
    assert select_harness(raw, "stop").request.directory == tmp_path


@pytest.mark.parametrize(
    ("invalid_stop", "message"),
    [
        pytest.param(
            antigravity_event(event="Stop"),
            "Missing Antigravity workspace",
            id="no-workspace",
        ),
        pytest.param(
            antigravity_event(event="PostInvocation"),
            "Unexpected Antigravity hook event",
            id="other-event",
        ),
    ],
)
def test_rejects_stop_when_workspace_or_event_is_invalid(
    *, invalid_stop: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        select_harness(invalid_stop, "stop")


def test_rejects_payload_when_antigravity_continuation_is_a_string() -> None:
    raw = antigravity_event(event="Stop", cwd=".", continuationActive="false")
    with pytest.raises(ValidationError, match="continuationActive"):
        select_harness(raw, "stop")


def test_antigravity_preserves_result_when_reported_edit_has_findings(
    tmp_path: Path,
) -> None:
    raw = antigravity_event(
        cwd=str(tmp_path),
        conversationId="conversation",
        toolCall={"name": "write_file", "args": {"Path": "target.py"}},
        result="Saved",
    )

    harness = select_harness(raw, "post-edit")

    assert isinstance(harness, Antigravity)
    request = harness.request
    assert isinstance(request, PostEditInput)
    assert request.directory == tmp_path.resolve()
    assert request.session_id == "conversation"
    assert request.paths == [(tmp_path / "target.py").resolve()]
    assert harness.write("finding") == HookResult(
        stdout=json.dumps({"overwriteResult": "Saved\n\nfinding"}) + "\n"
    )


def test_antigravity_stop_is_a_continuation_when_continuation_is_active(
    tmp_path: Path,
) -> None:
    raw = antigravity_event(
        event="Stop",
        cwd=str(tmp_path),
        conversationId="conversation",
        continuationActive=True,
    )

    harness = select_harness(raw, "stop")

    assert isinstance(harness, Antigravity)
    request = harness.request
    assert isinstance(request, StopInput)
    assert request.directory == tmp_path.resolve()
    assert request.session_id == "conversation"
    assert request.continuation
    assert harness.write("finding") == HookResult(
        stdout=json.dumps({"decision": "continue", "reason": "finding"}) + "\n"
    )


def test_antigravity_stop_is_not_a_continuation_when_it_is_inactive(
    tmp_path: Path,
) -> None:
    raw = antigravity_event(
        event="Stop",
        cwd=str(tmp_path),
        conversationId="conversation",
        continuationActive=False,
    )

    harness = select_harness(raw, "stop")

    assert isinstance(harness, Antigravity)
    request = harness.request
    assert isinstance(request, StopInput)
    assert not request.continuation


def test_cursor_matches_only_known_events_and_conversations_when_payload_has_one() -> (
    None
):
    assert Cursor.matches(HookPayload(hook_event_name="afterFileEdit"))
    assert Cursor.matches(HookPayload(conversation_id="conversation"))
    assert not Cursor.matches(HookPayload(hook_event_name="other"))


def test_cursor_ignores_paths_when_event_is_after_file_edit(tmp_path: Path) -> None:
    raw = json.dumps({
        "cwd": str(tmp_path),
        "hook_event_name": "afterFileEdit",
        "tool_input": {"path": "target.py"},
        "conversation_id": "conversation",
    })

    harness = select_harness(raw, "post-edit")

    assert isinstance(harness, Cursor)
    request = harness.request
    assert isinstance(request, PostEditInput)
    assert request.paths == []
    assert harness.write("finding") == HookResult(
        stdout=json.dumps({"additional_context": "finding"})
    )


def test_cursor_stop_falls_back_to_conversation_id_when_event_name_is_absent(
    tmp_path: Path,
) -> None:
    raw = json.dumps({
        "cwd": str(tmp_path),
        "conversation_id": "conversation",
    })

    harness = select_harness(raw, "stop")

    assert isinstance(harness, Cursor)
    request = harness.request
    assert isinstance(request, StopInput)
    assert request.session_id == "conversation"
    assert not request.continuation
    assert harness.write("finding") == HookResult(
        stdout=json.dumps({"followup_message": "finding"})
    )


def test_cursor_uses_conversation_id_and_tool_path_when_session_id_is_absent(
    tmp_path: Path,
) -> None:
    raw = json.dumps({
        "cwd": str(tmp_path),
        "hook_event_name": "postToolUse",
        "tool_input": {"path": "target.py"},
        "conversation_id": "conversation",
    })

    harness = select_harness(raw, "post-edit")

    assert isinstance(harness, Cursor)
    request = harness.request
    assert isinstance(request, PostEditInput)
    assert request.session_id == "conversation"
    assert request.paths == [(tmp_path / "target.py").resolve()]


def test_cursor_stop_is_a_continuation_when_loop_count_is_set(
    tmp_path: Path,
) -> None:
    raw = json.dumps({
        "cwd": str(tmp_path),
        "hook_event_name": "stop",
        "conversation_id": "conversation",
        "loop_count": 1,
    })

    harness = select_harness(raw, "stop")

    assert isinstance(harness, Cursor)
    request = harness.request
    assert isinstance(request, StopInput)
    assert request.continuation

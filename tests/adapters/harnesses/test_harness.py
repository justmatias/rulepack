import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from rulepack.adapters.harnesses import Cursor, HookPayload, select_harness
from rulepack.core.models.hook import HookEvent, HookResult, PostEditInput, StopInput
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


def test_antigravity_reads_the_edit_when_the_tool_reports_a_result(
    tmp_path: Path,
) -> None:
    raw = antigravity_event(
        cwd=str(tmp_path),
        conversationId="conversation",
        toolCall={"name": "write_file", "args": {"Path": "target.py"}},
        result="Saved",
    )

    request = select_harness(raw, "post-edit").request

    assert request == PostEditInput(
        directory=tmp_path.resolve(),
        session_id="conversation",
        paths=[(tmp_path / "target.py").resolve()],
    )


@pytest.mark.parametrize("active", [True, False], ids=["active", "inactive"])
def test_antigravity_reads_the_continuation_when_stopping(
    *, tmp_path: Path, active: bool
) -> None:
    raw = antigravity_event(
        event="Stop",
        cwd=str(tmp_path),
        conversationId="conversation",
        continuationActive=active,
    )

    request = select_harness(raw, "stop").request

    assert request == StopInput(
        directory=tmp_path.resolve(), session_id="conversation", continuation=active
    )


@pytest.mark.parametrize(
    ("payload", "matched"),
    [
        pytest.param({"hook_event_name": "afterFileEdit"}, True, id="known-event"),
        pytest.param({"conversation_id": "conversation"}, True, id="conversation"),
        pytest.param({"hook_event_name": "other"}, False, id="other-event"),
    ],
)
def test_cursor_matches_when_the_payload_has_an_event_or_conversation(
    *, payload: dict[str, str], matched: bool
) -> None:
    assert Cursor.matches(HookPayload.model_validate(payload)) is matched


@pytest.mark.parametrize(
    ("hook_event_name", "session_id", "paths"),
    [
        pytest.param("postToolUse", "conversation", ["target.py"], id="post-tool-use"),
        pytest.param("afterFileEdit", "", [], id="after-file-edit"),
    ],
)
def test_cursor_reads_the_edit_when_the_session_id_is_absent(
    *, tmp_path: Path, hook_event_name: str, session_id: str, paths: list[str]
) -> None:
    raw = json.dumps({
        "cwd": str(tmp_path),
        "hook_event_name": hook_event_name,
        "tool_input": {"path": "target.py"},
        "conversation_id": "conversation",
    })

    request = select_harness(raw, "post-edit").request

    assert request == PostEditInput(
        directory=tmp_path,
        session_id=session_id,
        paths=[(tmp_path / path).resolve() for path in paths],
    )


@pytest.mark.parametrize(
    ("payload", "continuation"),
    [
        pytest.param({}, False, id="no-event-name"),
        pytest.param(
            {"hook_event_name": "stop", "loop_count": 1}, True, id="loop-count"
        ),
    ],
)
def test_cursor_reads_the_continuation_when_stopping(
    *, tmp_path: Path, payload: dict[str, object], continuation: bool
) -> None:
    raw = json.dumps({
        "cwd": str(tmp_path),
        "conversation_id": "conversation",
        **payload,
    })

    request = select_harness(raw, "stop").request

    assert request == StopInput(
        directory=tmp_path, session_id="conversation", continuation=continuation
    )


@pytest.mark.parametrize(
    ("raw", "event", "response"),
    [
        pytest.param(
            antigravity_event(cwd=".", result="Saved"),
            "post-edit",
            json.dumps({"overwriteResult": "Saved\n\nfinding"}) + "\n",
            id="antigravity-post-edit",
        ),
        pytest.param(
            antigravity_event(event="Stop", cwd="."),
            "stop",
            json.dumps({"decision": "continue", "reason": "finding"}) + "\n",
            id="antigravity-stop",
        ),
        pytest.param(
            json.dumps({"cwd": ".", "conversation_id": "conversation"}),
            "post-edit",
            json.dumps({"additional_context": "finding"}),
            id="cursor-post-edit",
        ),
        pytest.param(
            json.dumps({"cwd": ".", "conversation_id": "conversation"}),
            "stop",
            json.dumps({"followup_message": "finding"}),
            id="cursor-stop",
        ),
    ],
)
def test_write_uses_the_harness_response_shape_when_reporting(
    *, raw: str, event: HookEvent, response: str
) -> None:
    harness = select_harness(raw, event)

    assert harness.write("finding") == HookResult(stdout=response)

import json
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from .helpers import write_user_rule


@pytest.fixture
def _isolate_temp_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("TMPDIR", "TEMP", "TMP"):
        monkeypatch.setenv(name, str(tmp_path))


@pytest.fixture(autouse=True)
def user_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(home))
    return home


@pytest.fixture
def _write_personal_rule(user_home: Path, lint_sandbox: Path) -> None:
    write_user_rule(
        user_home=user_home, lint_sandbox=lint_sandbox, rule_id="personal-error"
    )


@pytest.fixture
def _write_conflicting_personal_rule(user_home: Path, lint_sandbox: Path) -> None:
    write_user_rule(
        user_home=user_home, lint_sandbox=lint_sandbox, rule_id="sample-error"
    )


@pytest.fixture(params=["post-edit", "stop"])
def hook_event(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _append_long_note_to_sample_warning(lint_sandbox: Path) -> None:
    """A 10 KB note with a newline, a tab, an escape and a bidi override in it."""
    rule = lint_sandbox / "lint" / "rules" / "sample-warning.yml"
    with rule.open("a", encoding="utf-8") as stream:
        stream.write('note: "Use\\n\\tlogging\\u001b\\u202e ' + "x" * 10_000 + '"\n')


@pytest.fixture
def _write_repeated_warning_target(lint_sandbox: Path) -> None:
    (lint_sandbox / "target.py").write_text("print(1); print(2)\n", encoding="utf-8")


@pytest.fixture(params=[True, False])
def _configure_project(request: pytest.FixtureRequest, lint_sandbox: Path) -> None:
    if not request.param:
        (lint_sandbox / ".rulepack.toml").unlink()


@pytest.fixture
def run_hook(tmp_path: Path) -> Callable[..., subprocess.CompletedProcess[str]]:
    def run(
        *, repository: Path, event: str, notes: bool = False, **payload: object
    ) -> subprocess.CompletedProcess[str]:
        arguments = ["--notes"] if notes else []
        return subprocess.run(
            [sys.executable, "-m", "rulepack", "hook", event, *arguments],
            cwd=tmp_path,
            input=json.dumps({"cwd": str(repository), **payload}),
            capture_output=True,
            text=True,
            check=False,
        )

    return run


@pytest.fixture
def _enable_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("RULEPACK_TIMING_ENABLED", "true")


@pytest.fixture
def _unset_timings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RULEPACK_TIMING_ENABLED", raising=False)


@pytest.fixture
def bare_except_source() -> str:
    return "try:\n    value = 1\nexcept:\n    raise\n"


@pytest.fixture
def violating_target(lint_sandbox: Path, bare_except_source: str) -> Path:
    target = lint_sandbox / "target.py"
    target.write_text(bare_except_source, encoding="utf-8")
    return target


@pytest.fixture
def two_finding_target(lint_sandbox: Path, bare_except_source: str) -> Path:
    target = lint_sandbox / "target.py"
    target.write_text(bare_except_source + "print(1)\n", encoding="utf-8")
    return target


@pytest.fixture(params=["invalid/target.py", "target.txt"])
def unscanned_target(
    *, lint_sandbox: Path, bare_except_source: str, request: pytest.FixtureRequest
) -> Path:
    """A violating file that the sample config excludes or does not scan."""
    target = lint_sandbox / request.param
    target.write_text(bare_except_source, encoding="utf-8")
    return target


@pytest.fixture
def append_config(lint_sandbox: Path) -> Callable[[str], None]:
    def append(content: str) -> None:
        with (lint_sandbox / ".rulepack.toml").open("a", encoding="utf-8") as stream:
            stream.write("\n" + content)

    return append


@pytest.fixture(params=["  *** Add File: target.py", "*** Add File: target.py  "])
def padded_add_header(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def current_directory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "current"
    directory.mkdir()
    monkeypatch.chdir(directory)
    return Path.cwd()


@pytest.fixture(
    params=[
        {},
        {"stop_hook_active": False},
        {"loop_count": 0},
        {"stop_hook_active": False, "loop_count": 0},
    ]
)
def non_continuation_payload(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


@pytest.fixture(
    params=[
        {"stop_hook_active": True},
        {"loop_count": 1},
        {"stop_hook_active": False, "loop_count": 2},
    ]
)
def continuation_payload(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param


@pytest.fixture(params=[{"stop_hook_active": False}, {}])
def inactive_stop_flag(request: pytest.FixtureRequest) -> dict[str, object]:
    return request.param

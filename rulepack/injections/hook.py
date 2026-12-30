# Imports are local to each factory, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

import shutil
import time

from rulepack.core.ports import (
    HookEventPorts,
    HookSettingsReader,
    HookSetupPorts,
    SessionStateStore,
)

from .lint import build_lint_ports
from .storage import build_project_store


def build_session_state_store() -> SessionStateStore:
    from rulepack.adapters.sessions import SqliteSessionStateStore

    return SqliteSessionStateStore()


def build_hook_settings_reader() -> HookSettingsReader:
    from rulepack.adapters.harnesses import FileHookSettingsReader

    return FileHookSettingsReader()


def build_hook_event_ports() -> HookEventPorts:
    return HookEventPorts(
        lint=build_lint_ports(),
        state_store=build_session_state_store(),
        clock=time.monotonic,
    )


def is_executable_available(executable: str) -> bool:
    return shutil.which(executable) is not None


def build_hook_setup_ports() -> HookSetupPorts:
    return HookSetupPorts(
        projects=build_project_store(),
        hook_files=build_hook_settings_reader(),
        is_executable_available=is_executable_available,
    )

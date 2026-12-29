# Imports are local to each factory, so a command loads only what it uses.
# pylint: disable=import-outside-toplevel

import shutil
import time

from dishka import Provider, Scope

from rulepack.core.ports import (
    HookEventPorts,
    HookSettingsReader,
    HookSetupPorts,
    LintPorts,
    ProjectStore,
    SessionStateStore,
)


def provide_session_state_store() -> SessionStateStore:
    from rulepack.adapters.sessions import SqliteSessionStateStore

    return SqliteSessionStateStore()


def provide_hook_settings_reader() -> HookSettingsReader:
    from rulepack.adapters.harnesses import FileHookSettingsReader

    return FileHookSettingsReader()


def provide_hook_event_ports(
    *, lint: LintPorts, state_store: SessionStateStore
) -> HookEventPorts:
    return HookEventPorts(lint=lint, state_store=state_store, clock=time.monotonic)


def is_executable_available(executable: str) -> bool:
    return shutil.which(executable) is not None


def provide_hook_setup_ports(
    *, projects: ProjectStore, hook_files: HookSettingsReader
) -> HookSetupPorts:
    return HookSetupPorts(
        projects=projects,
        hook_files=hook_files,
        is_executable_available=is_executable_available,
    )


hook_provider = Provider(scope=Scope.APP)
hook_provider.provide(provide_session_state_store)
hook_provider.provide(provide_hook_settings_reader)
hook_provider.provide(provide_hook_event_ports)
hook_provider.provide(provide_hook_setup_ports)

import contextlib
from collections.abc import Generator
from pathlib import Path

from rulepack.core.errors import ToolNotFoundError
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import EngineError
from rulepack.core.models.rules import PackCheck, RuleSelection
from rulepack.core.ports import (
    LoadedChecks,
    PhaseObserver,
    PreparedScanner,
    RuleEngine,
)


def find_loaded_local_ids(
    *, local: LoadedChecks, root: Path, local_ids: set[str], rival_ids: set[str]
) -> set[str]:
    """The local IDs whose rule files ast-grep loads, not the ones it ignores.

    Only an ID that a pack or personal rule shares changes which rule runs,
    so ast-grep is asked only when there is one.
    """
    if not local_ids & rival_ids:
        return local_ids
    # On a failure here, the scan meets the same one and reports it.
    try:
        loaded = local.inspect_local(root=root, enable_all=True)
    except ToolNotFoundError:
        return local_ids
    if isinstance(loaded, EngineError):
        return local_ids
    return local_ids & loaded.keys()


def plan_scanner(
    *,
    config: ResolvedConfig,
    checks: dict[str, PackCheck],
    user_rules: Path | None,
    engine: RuleEngine,
) -> tuple[contextlib.AbstractContextManager[PreparedScanner | None], RuleSelection]:
    """Select the rules and the scanner to open, without opening it yet."""
    needs_temporary_config = bool(config.values.packs) or user_rules is not None
    # With no packs or user rules, ast-grep reads the rule files itself and skips
    # any its `.ignore` lists, so a file only it can skip must not fail here.
    local = engine.load_project_checks(
        checks_dir=config.checks_dir, skip_unreadable=not needs_temporary_config
    )
    project_checks = list(local.project_checks)
    user_checks = engine.read_user_checks(user_rules) if user_rules is not None else []
    local_ids = find_loaded_local_ids(
        local=local,
        root=config.root,
        local_ids={document.id for _, document in project_checks},
        rival_ids=checks.keys()
        | {document.id for documents in user_checks for document in documents},
    )
    selection = RuleSelection.select(
        project_checks=project_checks,
        local_ids=local_ids,
        checks=checks,
        user_checks=user_checks,
        overrides=config.values.pack_overrides,
    )
    scanner = local.open_scanner(
        pack_bodies=[
            selection.build_pack_check_body(check_id)
            for check_id in sorted(selection.selected)
        ],
        user_groups=[
            [document.body for document in documents]
            for documents in selection.user_checks
        ],
        needs_temporary_config=needs_temporary_config,
    )
    return scanner, selection


@contextlib.contextmanager
def open_lint_scanner(
    *,
    config: ResolvedConfig,
    checks: dict[str, PackCheck],
    user_rules: Path | None,
    engine: RuleEngine,
    observe_phase: PhaseObserver,
) -> Generator[tuple[PreparedScanner | None, RuleSelection], None, None]:
    """Open a scanner alongside the rule selection used to build it.

    Use the repo's checks when they are the only source. Otherwise add the pack
    `checks` and any user rules to them until the caller is done. The scanner is
    None when there are no checks.
    """
    with contextlib.ExitStack() as stack:
        with observe_phase("merged_config"):
            source, selection = plan_scanner(
                config=config, checks=checks, user_rules=user_rules, engine=engine
            )
            scanner = stack.enter_context(source)
        yield scanner, selection

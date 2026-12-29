import contextlib
from collections.abc import Generator
from pathlib import Path

from rulepack.adapters.runtime import measure_phase
from rulepack.core.models.config import ResolvedConfig
from rulepack.core.models.lint import EngineError
from rulepack.core.models.rules import PackCheck, RuleDocument, RuleSelection
from rulepack.core.ports import SourceVcs
from rulepack.engine import ToolNotFoundError, run_inspection
from rulepack.packs import load_pack_checks
from rulepack.sgconfig import (
    ChecksRoot,
    Sgconfig,
    dump_yaml_all,
    list_rule_yaml,
    read_rule_documents,
)


def render_pack_checks(selection: RuleSelection) -> list[str]:
    """One multi-document rule file, or none when no check is selected."""
    bodies = [
        selection.build_pack_check_body(check_id)
        for check_id in sorted(selection.selected)
    ]
    return [dump_yaml_all(bodies)] if bodies else []


def find_loaded_local_ids(
    *,
    checks_root: ChecksRoot | None,
    root: Path,
    local_ids: set[str],
    rival_ids: set[str],
) -> set[str]:
    """The local IDs whose rule files ast-grep loads, not the ones it ignores.

    Only an ID that a pack or personal rule shares changes which rule runs,
    so ast-grep is asked only when there is one.
    """
    if checks_root is None or not local_ids & rival_ids:
        return local_ids
    # On a failure here, the scan meets the same one and reports it.
    with checks_root.open_config() as path:
        try:
            loaded = run_inspection(root=root, sgconfig=path, enable_all=True)
        except ToolNotFoundError:
            return local_ids
    if isinstance(loaded, EngineError):
        return local_ids
    return local_ids & loaded.keys()


def load_user_checks(user_rules: Path) -> list[list[RuleDocument]]:
    return [list(read_rule_documents(path)) for path in list_rule_yaml(user_rules)]


def plan_sgconfig(
    *,
    config: ResolvedConfig,
    checks: dict[str, PackCheck],
    user_rules: Path | None,
) -> tuple[contextlib.AbstractContextManager[Path] | None, RuleSelection]:
    """Select the rules and the config to open, without writing it yet."""
    needs_temporary_config = bool(config.values.packs) or user_rules is not None
    local = ChecksRoot.load(checks_dir=config.checks_dir)
    sgconfig = local.sgconfig if local is not None else Sgconfig()
    # With no packs or user rules, ast-grep reads the rule files itself and skips
    # any its `.ignore` lists, so a file only it can skip must not fail here.
    project_checks = list(
        sgconfig.iter_rule_documents(skip_unreadable=not needs_temporary_config)
    )
    overrides = config.values.pack_overrides
    user_checks = load_user_checks(user_rules) if user_rules is not None else []
    local_ids = find_loaded_local_ids(
        checks_root=local,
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
        overrides=overrides,
    )
    if not needs_temporary_config:
        return (local.open_config() if local is not None else None), selection
    rule_files: dict[str, list[str]] = {}
    if config.values.packs:
        rule_files["rules"] = render_pack_checks(selection)
    if user_rules is not None:
        rule_files["user-rules"] = [
            dump_yaml_all(document.body for document in documents)
            for documents in selection.user_checks
        ]
    return sgconfig.open_temporary(rule_files=rule_files), selection


@contextlib.contextmanager
def open_lint_sgconfig(
    *, config: ResolvedConfig, sources: SourceVcs, user_rules: Path | None = None
) -> Generator[tuple[Path | None, RuleSelection], None, None]:
    """Open the ast-grep config alongside the rule selection used to build it.

    Open the repo's checks when they are the only source. Otherwise write a
    temporary config with the pack checks and any user rules, and remove it
    when the caller is done. The path is None when there are no checks.
    """
    with measure_phase("packs"):
        checks = load_pack_checks(config=config, sources=sources)
    with contextlib.ExitStack() as stack:
        with measure_phase("merged_config"):
            source, selection = plan_sgconfig(
                config=config, checks=checks, user_rules=user_rules
            )
            path = stack.enter_context(source) if source is not None else None
        yield path, selection

import contextlib
import tempfile
from collections.abc import Generator
from pathlib import Path
from typing import Literal

from pydantic import Field

from rulepack.config import ConfigError, ResolvedConfig
from rulepack.engine import ToolNotFoundError
from rulepack.packs import PackCheck, load_pack_checks
from rulepack.sgconfig import (
    SGCONFIG_FILE_NAME,
    ChecksRoot,
    RuleDocument,
    Sgconfig,
    dump_yaml_all,
    list_rule_yaml,
    read_rule_documents,
)
from rulepack.utils import StrictModel, measure_phase

from .inspection import inspect_rule_severities
from .selection import RuleSelection

RuleFolder = Literal["rules", "user-rules"]


class GeneratedSgconfig(StrictModel):
    sgconfig: Sgconfig = Field(
        description="The repo's config, before the generated folders are added."
    )
    rule_files: dict[RuleFolder, list[str]] = Field(
        description="The YAML text of each file in a generated rule folder, by folder.",
    )

    @contextlib.contextmanager
    def open_config(self) -> Generator[Path, None, None]:
        """Yield a temporary config with the generated folders, then remove it."""
        with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
            root = Path(directory)
            sgconfig = self.sgconfig
            for name, texts in self.rule_files.items():
                write_yaml_files(root / name, texts)
                sgconfig = sgconfig.add_rule_directory(root / name)
            path = root / SGCONFIG_FILE_NAME
            path.write_text(sgconfig.dump_yaml(), encoding="utf-8")
            yield path


class SgconfigPlan(StrictModel):
    selection: RuleSelection = Field(
        description="Which checks run, and why the others do not."
    )
    source: GeneratedSgconfig | ChecksRoot | None = Field(
        description="The temporary config to write, or the local checks root to open."
    )


class OpenedSgconfig(StrictModel):
    path: Path | None = Field(
        description="The sgconfig to scan with; None when there are no checks."
    )
    selection: RuleSelection = Field(
        description="Which checks run, and why the others do not."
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
    with checks_root.open_config() as path:
        try:
            loaded = inspect_rule_severities(sgconfig=path, root=root, enable_all=True)
        except (ConfigError, ToolNotFoundError):
            # The scan meets the same failure and reports it.
            return local_ids
    return local_ids & loaded.keys()


def load_user_checks(user_rules: Path) -> list[list[RuleDocument]]:
    return [list(read_rule_documents(path)) for path in list_rule_yaml(user_rules)]


def plan_sgconfig(
    *,
    config: ResolvedConfig,
    checks: dict[str, PackCheck],
    user_rules: Path | None,
) -> SgconfigPlan:
    """Select the rules, and the files a temporary config needs, without writing it."""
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
        return SgconfigPlan(selection=selection, source=local)
    rule_files: dict[RuleFolder, list[str]] = {}
    if config.values.packs:
        rule_files["rules"] = render_pack_checks(selection)
    if user_rules is not None:
        rule_files["user-rules"] = [
            dump_yaml_all(document.body for document in documents)
            for documents in selection.user_checks
        ]
    return SgconfigPlan(
        selection=selection,
        source=GeneratedSgconfig(sgconfig=sgconfig, rule_files=rule_files),
    )


def write_yaml_files(directory: Path, texts: list[str]) -> None:
    directory.mkdir()
    for index, text in enumerate(texts):
        (directory / f"{index}.yml").write_text(text, encoding="utf-8")


@contextlib.contextmanager
def open_lint_sgconfig(
    *, config: ResolvedConfig, user_rules: Path | None = None
) -> Generator[OpenedSgconfig, None, None]:
    """Open the ast-grep config alongside the rule selection used to build it.

    Open the repo's checks when they are the only source. Otherwise write a
    temporary config with the pack checks and any user rules, and remove it
    when the caller is done.
    """
    with measure_phase("packs"):
        checks = load_pack_checks(config)
    with contextlib.ExitStack() as stack:
        with measure_phase("merged_config"):
            plan = plan_sgconfig(config=config, checks=checks, user_rules=user_rules)
            source = plan.source
            path = (
                stack.enter_context(source.open_config())
                if source is not None
                else None
            )
        yield OpenedSgconfig(path=path, selection=plan.selection)

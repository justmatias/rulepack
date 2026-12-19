import contextlib
import logging
import tempfile
from collections.abc import Generator
from pathlib import Path

import yaml
from pydantic import Field

from rulepack.config import ResolvedConfig, StrictModel
from rulepack.packs import (
    Pack,
    collect_pack_checks,
    load_packs,
)
from rulepack.sgconfig import (
    RuleDocument,
    Sgconfig,
    list_rule_yaml,
    load_checks_root,
    read_rule_documents,
)
from rulepack.utils import measure_phase

from .extensions import rule_file_extensions
from .inspection import inspect_rule_severities
from .selection import RuleSelection

logger = logging.getLogger(__name__)


class GeneratedSgconfig(StrictModel):
    sgconfig: Sgconfig = Field(
        description="The repo's config, before the generated folders are added."
    )
    rule_files: dict[str, list[str]] = Field(
        description="The YAML text of each file in a generated rule folder, by folder.",
    )


_FILE_EXTENSIONS_DESCRIPTION = (
    "Extensions targeted scans keep for the active rules, or "
    "None when a rule language is unknown."
)


class SgconfigPlan(StrictModel):
    selection: RuleSelection
    source: GeneratedSgconfig | Path | None = Field(
        description="The temporary config to write, else the repo's sgconfig as is."
    )
    file_extensions: frozenset[str] | None = Field(
        description=_FILE_EXTENSIONS_DESCRIPTION
    )


class OpenedSgconfig(StrictModel):
    path: Path | None = Field(
        description="The ast-grep config to run; None when there are no checks."
    )
    selection: RuleSelection
    file_extensions: frozenset[str] | None = Field(
        description=_FILE_EXTENSIONS_DESCRIPTION
    )


def render_pack_checks(selection: RuleSelection) -> list[str]:
    return [
        yaml.safe_dump(selection.build_pack_check_body(check_id))
        for check_id in sorted(selection.selected)
    ]


def find_loaded_local_ids(
    *, sgconfig: Sgconfig, root: Path, local_ids: set[str], rival_ids: set[str]
) -> set[str]:
    """The local IDs whose rule files ast-grep loads, not the ones it ignores.

    Only an ID that a pack or personal rule shares changes which rule runs,
    so ast-grep is asked only when there is one.
    """
    if not local_ids & rival_ids:
        return local_ids
    with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
        path = write_generated_sgconfig(
            Path(directory),
            GeneratedSgconfig(sgconfig=sgconfig, rule_files={}),
        )
        loaded = inspect_rule_severities(sgconfig=path, root=root, enable_all=True)
    return local_ids & loaded.keys()


def read_user_checks(user_rules: Path) -> list[list[RuleDocument]]:
    return [list(read_rule_documents(path)) for path in list_rule_yaml(user_rules)]


def plan_sgconfig(
    *,
    config: ResolvedConfig,
    packs: list[Pack],
    user_rules: Path | None,
) -> SgconfigPlan:
    """Select the rules, and the files a temporary config needs, without writing it."""
    needs_temporary_config = bool(packs) or user_rules is not None
    local = load_checks_root(checks_dir=config.checks_dir)
    sgconfig = local.sgconfig or Sgconfig()
    # With no packs or user rules, ast-grep reads the rule files itself and skips
    # any its `.ignore` lists, so a file only it can skip must not fail here.
    project_checks = list(
        sgconfig.iter_rule_documents(skip_unreadable=not needs_temporary_config)
    )
    overrides = config.values.pack_overrides
    checks = collect_pack_checks(packs, overrides)
    user_checks = read_user_checks(user_rules) if user_rules is not None else []
    local_ids = find_loaded_local_ids(
        sgconfig=sgconfig,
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
    file_extensions = rule_file_extensions(selection, sgconfig)
    if not needs_temporary_config and (
        local.sgconfig_path is not None or local.sgconfig is None
    ):
        return SgconfigPlan(
            selection=selection,
            source=local.sgconfig_path,
            file_extensions=file_extensions,
        )
    rule_files: dict[str, list[str]] = {}
    if packs:
        rule_files["rules"] = render_pack_checks(selection)
    if user_rules is not None:
        rule_files["user-rules"] = [
            yaml.safe_dump_all(document.body for document in documents)
            for documents in selection.user_checks
        ]
    return SgconfigPlan(
        selection=selection,
        source=GeneratedSgconfig(sgconfig=sgconfig, rule_files=rule_files),
        file_extensions=file_extensions,
    )


def write_yaml_files(directory: Path, texts: list[str]) -> None:
    directory.mkdir()
    for index, text in enumerate(texts):
        (directory / f"{index}.yml").write_text(text, encoding="utf-8")


def write_generated_sgconfig(root: Path, generated: GeneratedSgconfig) -> Path:
    sgconfig = generated.sgconfig
    for name, texts in generated.rule_files.items():
        write_yaml_files(root / name, texts)
        sgconfig = sgconfig.add_rule_directory(root / name)
    path = root / "sgconfig.yml"
    path.write_text(sgconfig.dump_yaml(), encoding="utf-8")
    return path


@contextlib.contextmanager
def open_lint_sgconfig(
    *, config: ResolvedConfig, user_rules: Path | None = None
) -> Generator[OpenedSgconfig, None, None]:
    """Open the ast-grep config alongside the rule selection used to build it.

    Use the repo's sgconfig directly when it is the only source. Otherwise
    write a temporary config with the pack checks and any user rules, and
    remove it when the caller is done.
    """
    with measure_phase("packs"):
        packs = load_packs(config)
    with contextlib.ExitStack() as stack:
        with measure_phase("merged_config"):
            plan = plan_sgconfig(config=config, packs=packs, user_rules=user_rules)
            source = plan.source
            if isinstance(source, GeneratedSgconfig):
                directory = stack.enter_context(
                    tempfile.TemporaryDirectory(prefix="rulepack-")
                )
                source = write_generated_sgconfig(Path(directory), source)
        selection = plan.selection
        for check_id in sorted(selection.local_ids & selection.checks.keys()):
            logger.info("lint: the repo's check %s replaces the pack check", check_id)
        yield OpenedSgconfig(
            path=source,
            selection=selection,
            file_extensions=plan.file_extensions,
        )

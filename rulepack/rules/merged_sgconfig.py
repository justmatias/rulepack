import contextlib
import logging
import tempfile
from collections.abc import Generator, Iterator
from pathlib import Path

import yaml
from pydantic import Field

from rulepack.config import PackOverrides, ResolvedConfig, StrictModel
from rulepack.packs import (
    Pack,
    PackCheck,
    collect_pack_checks,
    load_packs,
    resolve_inside,
)
from rulepack.sgconfig import (
    RuleDocument,
    Sgconfig,
    YamlEncodingError,
    list_rule_yaml,
    load_checks_root,
    read_rule_documents,
)
from rulepack.utils import measure_phase

from .inspection import inspect_rule_severities

logger = logging.getLogger(__name__)


class PackRuleSelection(StrictModel):
    checks: dict[str, PackCheck]
    selected: set[str]
    exclusions: dict[str, str]
    project_checks: list[tuple[Path, RuleDocument]]
    local_ids: set[str] = Field(
        description="The IDs of project checks that ast-grep loads, which take "
        "precedence over pack and personal rules."
    )


class GeneratedSgconfig(StrictModel):
    sgconfig: Sgconfig = Field(
        description="The repo's config, before the generated folders are added."
    )
    rule_files: dict[str, list[str]] = Field(
        description="The YAML text of each file in a generated rule folder, by folder.",
    )
    test_files: dict[str, list[str]] = Field(
        description="The YAML text of each file in a generated test folder, by folder.",
    )


class SgconfigPlan(StrictModel):
    selection: PackRuleSelection
    source: GeneratedSgconfig | Path | None = Field(
        description="The temporary config to write, else the repo's sgconfig as is."
    )


class OpenedSgconfig(StrictModel):
    path: Path | None
    pack_selection: PackRuleSelection


def find_user_rules() -> Path | None:
    directory = Path.home() / ".config" / "rulepack" / "lint" / "rules"
    return directory if directory.is_dir() else None


def iter_local_checks(
    sgconfig: Sgconfig, *, skip_unreadable: bool = False
) -> Iterator[tuple[Path, RuleDocument]]:
    for directory in sgconfig.rule_directories:
        for path in list_rule_yaml(directory):
            try:
                for document in read_rule_documents(path):
                    yield path, document
            except (OSError, YamlEncodingError, yaml.YAMLError):
                if not skip_unreadable:
                    raise


def resolve_pack_exclusions(
    *, checks: dict[str, PackCheck], local_ids: set[str], overrides: PackOverrides
) -> dict[str, str]:
    return {
        **dict.fromkeys(overrides.disable, "disabled by pack_overrides.disable"),
        **dict.fromkeys(local_ids & checks.keys(), "replaced by a project rule"),
    }


def apply_pack_severity(
    document: RuleDocument, overrides: PackOverrides
) -> dict[object, object]:
    if document.id in overrides.severity:
        return {**document.body, "severity": overrides.severity[document.id]}
    return document.body


def render_pack_checks(
    *, checks: dict[str, PackCheck], selected: set[str], overrides: PackOverrides
) -> list[str]:
    return [
        yaml.safe_dump(apply_pack_severity(checks[check_id].document, overrides))
        for check_id in sorted(selected)
    ]


def render_pack_tests(checks: dict[str, PackCheck], selected: set[str]) -> list[str]:
    directories_by_source: dict[Path, dict[Path, set[str]]] = {}
    for check_id in selected:
        check = checks[check_id]
        check_ids_by_directory = directories_by_source.setdefault(check.source_root, {})
        for test_directory in check.test_directories:
            check_ids_by_directory.setdefault(test_directory, set()).add(check_id)
    return [
        yaml.safe_dump_all(case.body for case in cases)
        for source_root, check_ids_by_directory in sorted(directories_by_source.items())
        for cases in iter_pack_test_documents_by_file(
            check_ids_by_directory, source_root=source_root
        )
        if cases
    ]


def iter_pack_test_documents_by_file(
    check_ids_by_directory: dict[Path, set[str]], *, source_root: Path
) -> Iterator[list[RuleDocument]]:
    check_ids_by_file: dict[Path, set[str]] = {}
    for directory, check_ids in sorted(check_ids_by_directory.items()):
        for path in list_rule_yaml(directory):
            resolved = resolve_inside(
                root=source_root, relative=path, field_label="rule test"
            )
            check_ids_by_file.setdefault(resolved, set()).update(check_ids)
    for path, check_ids in check_ids_by_file.items():
        yield read_pack_test_cases(path, check_ids)


def read_pack_test_cases(path: Path, check_ids: set[str]) -> list[RuleDocument]:
    return [case for case in read_rule_documents(path) if case.id in check_ids]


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
            GeneratedSgconfig(sgconfig=sgconfig, rule_files={}, test_files={}),
        )
        loaded = inspect_rule_severities(sgconfig=path, root=root, enable_all=True)
    return local_ids & loaded.keys()


def select_pack_rules(
    *,
    project_checks: list[tuple[Path, RuleDocument]],
    checks: dict[str, PackCheck],
    local_ids: set[str],
    overrides: PackOverrides,
) -> PackRuleSelection:
    exclusions = resolve_pack_exclusions(
        checks=checks, local_ids=local_ids, overrides=overrides
    )
    for check_id in sorted(local_ids & checks.keys()):
        logger.info("lint: the repo's check %s replaces the pack check", check_id)
    return PackRuleSelection(
        checks=checks,
        selected=checks.keys() - exclusions.keys(),
        exclusions=exclusions,
        project_checks=project_checks,
        local_ids=local_ids,
    )


def read_user_checks(user_rules: Path) -> list[list[RuleDocument]]:
    return [list(read_rule_documents(path)) for path in list_rule_yaml(user_rules)]


def render_user_checks(
    user_checks: list[list[RuleDocument]], project_ids: set[str]
) -> list[str]:
    texts: list[str] = []
    for documents in user_checks:
        bodies = [
            document.body for document in documents if document.id not in project_ids
        ]
        if bodies:
            texts.append(yaml.safe_dump_all(bodies))
    return texts


def plan_sgconfig(
    *,
    config: ResolvedConfig,
    packs: list[Pack],
    include_tests: bool,
    user_rules: Path | None,
) -> SgconfigPlan:
    """Select the rules, and the files a temporary config needs, without writing it."""
    needs_temporary_config = bool(packs) or user_rules is not None
    local = load_checks_root(
        checks_dir=config.values.checks_dir,
        configured=config.origins["checks_dir"] != "default",
    )
    sgconfig = local.sgconfig or Sgconfig()
    # With no packs or user rules, ast-grep reads the rule files itself and skips
    # any its `.ignore` lists, so a file only it can skip must not fail here.
    project_checks = list(
        iter_local_checks(sgconfig, skip_unreadable=not needs_temporary_config)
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
    selection = select_pack_rules(
        project_checks=project_checks,
        checks=checks,
        local_ids=local_ids,
        overrides=overrides,
    )
    if not needs_temporary_config and (
        local.sgconfig_path is not None or local.sgconfig is None
    ):
        return SgconfigPlan(selection=selection, source=local.sgconfig_path)
    rule_files: dict[str, list[str]] = {}
    test_files: dict[str, list[str]] = {}
    if packs:
        rule_files["rules"] = render_pack_checks(
            checks=selection.checks, selected=selection.selected, overrides=overrides
        )
        if include_tests:
            test_files["tests"] = render_pack_tests(
                selection.checks, selection.selected
            )
    if user_rules is not None:
        # Selected pack checks count as the repo's own, so a user rule never repeats one.
        rule_files["user-rules"] = render_user_checks(
            user_checks, local_ids | selection.selected
        )
    return SgconfigPlan(
        selection=selection,
        source=GeneratedSgconfig(
            sgconfig=sgconfig, rule_files=rule_files, test_files=test_files
        ),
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
    for name, texts in generated.test_files.items():
        write_yaml_files(root / name, texts)
        sgconfig = sgconfig.add_test_directory(root / name)
    path = root / "sgconfig.yml"
    path.write_text(sgconfig.dump_yaml(), encoding="utf-8")
    return path


@contextlib.contextmanager
def open_sgconfig(
    *,
    config: ResolvedConfig,
    packs: list[Pack],
    include_tests: bool,
    user_rules: Path | None = None,
) -> Generator[OpenedSgconfig, None, None]:
    """Open the ast-grep config alongside the rule selection used to build it.

    Use the repo's sgconfig directly when it is the only source. Otherwise
    assemble a temporary config with the project checks and any user rules.
    """
    plan = plan_sgconfig(
        config=config, packs=packs, include_tests=include_tests, user_rules=user_rules
    )
    if not isinstance(plan.source, GeneratedSgconfig):
        yield OpenedSgconfig(path=plan.source, pack_selection=plan.selection)
        return
    with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
        path = write_generated_sgconfig(Path(directory), plan.source)
        yield OpenedSgconfig(path=path, pack_selection=plan.selection)


@contextlib.contextmanager
def open_lint_sgconfig(
    *, config: ResolvedConfig, include_tests: bool, user_rules: Path | None = None
) -> Generator[OpenedSgconfig, None, None]:
    """Load the config's packs, then open the sgconfig that combines them."""
    with measure_phase("packs"):
        packs = load_packs(config)
    with contextlib.ExitStack() as stack:
        with measure_phase("merged_config"):
            opened = stack.enter_context(
                open_sgconfig(
                    config=config,
                    packs=packs,
                    include_tests=include_tests,
                    user_rules=user_rules,
                )
            )
        yield opened

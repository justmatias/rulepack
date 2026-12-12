import contextlib
import logging
import tempfile
from collections.abc import Generator, Iterator
from pathlib import Path

import yaml
from pydantic import Field

from rulepack.config import ConfigError, PackOverrides, ResolvedConfig, StrictModel
from rulepack.packs import Pack, load_packs, resolve_inside
from rulepack.sgconfig import (
    RuleDocument,
    Sgconfig,
    find_sgconfig,
    list_rule_yaml,
    load_checks_sgconfig,
    read_rule_documents,
)
from rulepack.utils import measure_phase

logger = logging.getLogger(__name__)


class PackCheck(StrictModel):
    # `<source>/<pack>`, to name both packs when two define one id.
    pack: str
    document: RuleDocument
    test_directories: tuple[Path, ...]
    commit: str | None


class PackRuleSelection(StrictModel):
    checks: dict[str, PackCheck]
    selected: set[str]
    exclusions: dict[str, str]
    project_checks: list[tuple[Path, RuleDocument]]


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
            except (OSError, UnicodeError, yaml.YAMLError):
                if not skip_unreadable:
                    raise


def collect_pack_checks(packs: list[Pack]) -> dict[str, PackCheck]:
    """Every pack check by id; one id in two packs is an error."""
    checks: dict[str, PackCheck] = {}
    for pack in packs:
        qualified = pack.reference.qualified
        for check_id, document in pack.checks.items():
            if check_id in checks:
                raise ConfigError(
                    f"check {check_id!r} is in pack {checks[check_id].pack!r} "
                    f"and in pack {qualified!r}; select only one of them"
                )
            checks[check_id] = PackCheck(
                pack=qualified,
                document=document,
                test_directories=pack.test_directories,
                commit=pack.commit,
            )
    return checks


def resolve_pack_exclusions(
    *, checks: dict[str, PackCheck], local_ids: set[str], overrides: PackOverrides
) -> dict[str, str]:
    if unknown := (set(overrides.disable) | overrides.severity.keys()) - checks.keys():
        raise ConfigError(
            f"pack_overrides: unknown checks: {', '.join(sorted(unknown))}"
        )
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
    check_ids_by_directory: dict[Path, set[str]] = {}
    for check_id in selected:
        for test_directory in checks[check_id].test_directories:
            check_ids_by_directory.setdefault(test_directory, set()).add(check_id)
    texts: list[str] = []
    for tests_dir, check_ids in sorted(check_ids_by_directory.items()):
        for path in list_rule_yaml(tests_dir):
            resolved = resolve_inside(
                root=tests_dir,
                relative=path.relative_to(tests_dir),
                field_label="rule test",
            )
            if cases := read_pack_test_cases(resolved, check_ids):
                texts.append(yaml.safe_dump_all(case.body for case in cases))
    return texts


def read_pack_test_cases(path: Path, check_ids: set[str]) -> list[RuleDocument]:
    return [case for case in read_rule_documents(path) if case.id in check_ids]


def select_pack_rules(
    *,
    project_checks: list[tuple[Path, RuleDocument]],
    packs: list[Pack],
    overrides: PackOverrides,
) -> PackRuleSelection:
    checks = collect_pack_checks(packs)
    local_ids = {document.id for _, document in project_checks}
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
    )


def render_user_checks(user_rules: Path, project_ids: set[str]) -> list[str]:
    texts: list[str] = []
    for path in list_rule_yaml(user_rules):
        documents = [
            document.body
            for document in read_rule_documents(path)
            if document.id not in project_ids
        ]
        if documents:
            texts.append(yaml.safe_dump_all(documents))
    return texts


def plan_sgconfig(
    *,
    config: ResolvedConfig,
    packs: list[Pack],
    include_tests: bool,
    user_rules: Path | None,
) -> SgconfigPlan:
    """Select the rules, and the files a temporary config needs, without writing."""
    needs_temporary_config = bool(packs) or user_rules is not None
    local = find_sgconfig(config.values.checks_dir)
    local_sgconfig = load_checks_sgconfig(
        checks_dir=config.values.checks_dir,
        sgconfig_path=local,
        configured=config.sources["checks_dir"] != "default",
    )
    sgconfig = local_sgconfig or Sgconfig()
    # With no packs or user rules, ast-grep reads the rule files itself and skips
    # any its `.ignore` lists, so a file only it can skip must not fail here.
    project_checks = list(
        iter_local_checks(sgconfig, skip_unreadable=not needs_temporary_config)
    )
    overrides = config.values.pack_overrides
    selection = (
        select_pack_rules(
            project_checks=project_checks, packs=packs, overrides=overrides
        )
        if packs
        else PackRuleSelection(
            checks={}, selected=set(), exclusions={}, project_checks=project_checks
        )
    )
    if not needs_temporary_config and (local is not None or local_sgconfig is None):
        return SgconfigPlan(selection=selection, source=local)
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
        project_ids = {document.id for _, document in project_checks}
        rule_files["user-rules"] = render_user_checks(
            user_rules, project_ids | selection.selected
        )
    generated = GeneratedSgconfig(
        sgconfig=sgconfig, rule_files=rule_files, test_files=test_files
    )
    return SgconfigPlan(selection=selection, source=generated)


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

import contextlib
import logging
import tempfile
from collections.abc import Generator, Iterator
from pathlib import Path
from typing import Any

import yaml

from rulepack.config import ConfigError, PackOverrides, ResolvedConfig, StrictModel
from rulepack.packs import Pack, resolve_inside
from rulepack.sgconfig import (
    build_conventional_sgconfig,
    find_sgconfig,
    list_rule_yaml,
    read_rule_documents,
    read_sgconfig,
)

logger = logging.getLogger(__name__)


class PackCheck(StrictModel):
    # `<source>/<pack>`, to name both packs when two define one id.
    pack: str
    document: dict[str, Any]
    test_directories: tuple[Path, ...]
    commit: str | None


class PackRuleSelection(StrictModel):
    checks: dict[str, PackCheck]
    selected: set[str]
    exclusions: dict[str, str]
    project_checks: list[tuple[Path, dict[str, Any]]]


class OpenedSgconfig(StrictModel):
    path: Path | None
    project_data: dict[str, Any] | None = None
    pack_selection: PackRuleSelection | None = None


def find_user_rules() -> Path | None:
    directory = Path.home() / ".config" / "rulepack" / "lint" / "rules"
    return directory if directory.is_dir() else None


def read_local_sgconfig(path: Path) -> dict[str, Any]:
    """The repo's sgconfig with absolute paths."""
    data = read_sgconfig(path)
    for key in ("ruleDirs", "utilDirs"):
        if key in data:
            data[key] = [str(path.parent / directory) for directory in data[key]]
    for entry in data.get("testConfigs") or []:
        entry["testDir"] = str(path.parent / entry["testDir"])
    for entry in (data.get("customLanguages") or {}).values():
        entry["libraryPath"] = str(path.parent / entry["libraryPath"])
    return data


def iter_local_checks(
    data: dict[str, Any], *, skip_unreadable: bool = False
) -> Iterator[tuple[Path, dict[str, Any]]]:
    for directory in data.get("ruleDirs", []):
        for path in list_rule_yaml(Path(directory)):
            try:
                for entry in read_rule_documents(path):
                    if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                        yield path, entry
            except (OSError, UnicodeError, yaml.YAMLError):
                if not skip_unreadable:
                    raise


def collect_pack_checks(packs: list[Pack]) -> dict[str, PackCheck]:
    """Every pack check by id; one id in two packs is an error."""
    checks: dict[str, PackCheck] = {}
    for pack in packs:
        qualified = f"{pack.source}/{pack.name}"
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
    checks: dict[str, PackCheck], local_ids: set[str], overrides: PackOverrides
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
    document: dict[str, Any], overrides: PackOverrides
) -> dict[str, Any]:
    check_id = document["id"]
    if check_id in overrides.severity:
        return {**document, "severity": overrides.severity[check_id]}
    return document


def write_pack_checks(
    directory: Path,
    checks: dict[str, PackCheck],
    selected: set[str],
    overrides: PackOverrides,
) -> None:
    directory.mkdir()
    for index, check_id in enumerate(sorted(selected)):
        document = apply_pack_severity(checks[check_id].document, overrides)
        (directory / f"{index}.yml").write_text(
            yaml.safe_dump(document), encoding="utf-8"
        )


def write_pack_tests(
    directory: Path, checks: dict[str, PackCheck], selected: set[str]
) -> None:
    directory.mkdir()
    check_ids_by_directory: dict[Path, set[str]] = {}
    for check_id in selected:
        for test_directory in checks[check_id].test_directories:
            check_ids_by_directory.setdefault(test_directory, set()).add(check_id)
    index = 0
    for tests_dir, check_ids in sorted(check_ids_by_directory.items()):
        for path in list_rule_yaml(tests_dir):
            resolved = resolve_inside(
                tests_dir, path.relative_to(tests_dir), "rule test"
            )
            cases = read_pack_test_cases(resolved, check_ids)
            if cases:
                (directory / f"{index}.yml").write_text(
                    yaml.safe_dump_all(cases), encoding="utf-8"
                )
                index += 1


def read_pack_test_cases(path: Path, check_ids: set[str]) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for document in read_rule_documents(path):
        if document is None:
            continue
        if not isinstance(document, dict):
            raise ConfigError(f"{path}: every rule test must be a mapping")
        check_id = document.get("id")
        if not isinstance(check_id, str):
            raise ConfigError(f"{path}: every rule test needs a string id")
        if check_id in check_ids:
            cases.append(document)
    return cases


def select_pack_rules(
    *,
    project_checks: list[tuple[Path, dict[str, Any]]],
    packs: list[Pack],
    overrides: PackOverrides,
) -> PackRuleSelection:
    checks = collect_pack_checks(packs)
    local_ids = {document["id"] for _, document in project_checks}
    exclusions = resolve_pack_exclusions(checks, local_ids, overrides)
    for check_id in sorted(local_ids & checks.keys()):
        logger.info("lint: the repo's check %s replaces the pack check", check_id)
    return PackRuleSelection(
        checks=checks,
        selected=checks.keys() - exclusions.keys(),
        exclusions=exclusions,
        project_checks=project_checks,
    )


def add_pack_checks(
    *,
    data: dict[str, Any],
    directory: Path,
    selection: PackRuleSelection,
    overrides: PackOverrides,
    include_tests: bool,
) -> dict[str, Any]:
    write_pack_checks(
        directory / "rules", selection.checks, selection.selected, overrides
    )
    merged = {**data, "ruleDirs": [*data.get("ruleDirs", []), str(directory / "rules")]}
    if include_tests:
        write_pack_tests(directory / "tests", selection.checks, selection.selected)
        merged["testConfigs"] = [
            *(data.get("testConfigs") or []),
            {"testDir": str(directory / "tests")},
        ]
    return merged


def add_user_checks(
    *,
    data: dict[str, Any],
    directory: Path,
    user_rules: Path,
    project_ids: set[str],
) -> dict[str, Any]:
    directory.mkdir()
    for index, path in enumerate(list_rule_yaml(user_rules)):
        documents = []
        for document in read_rule_documents(path):
            if document is None:
                continue
            if not isinstance(document, dict) or not isinstance(
                document.get("id"), str
            ):
                raise ConfigError(f"{path}: every user rule needs a string id")
            if document["id"] not in project_ids:
                documents.append(document)
        if documents:
            (directory / f"{index}.yml").write_text(
                yaml.safe_dump_all(documents), encoding="utf-8"
            )
    return {**data, "ruleDirs": [*data.get("ruleDirs", []), str(directory)]}


def load_local_sgconfig(config: ResolvedConfig, local: Path | None) -> dict[str, Any]:
    if local is not None:
        return read_local_sgconfig(local)
    return build_conventional_sgconfig(
        config.values.checks_dir, required=config.sources["checks_dir"] != "default"
    )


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
    needs_temporary_config = bool(packs) or user_rules is not None
    local = find_sgconfig(config.values.checks_dir)
    if local is not None and not needs_temporary_config:
        yield OpenedSgconfig(path=local)
        return
    data = load_local_sgconfig(config, local)
    if not data and not needs_temporary_config:
        yield OpenedSgconfig(path=None)
        return
    project_checks = list(iter_local_checks(data)) if needs_temporary_config else []
    # Selected pack checks count as the repo's own, so a user rule never repeats one.
    project_ids = {document["id"] for _, document in project_checks}
    with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
        root = Path(directory)
        project_data = data
        selection = None
        if packs:
            overrides = config.values.pack_overrides
            selection = select_pack_rules(
                project_checks=project_checks, packs=packs, overrides=overrides
            )
            project_ids |= selection.selected
            data = add_pack_checks(
                data=data,
                directory=root,
                selection=selection,
                overrides=overrides,
                include_tests=include_tests,
            )
        if user_rules is not None:
            data = add_user_checks(
                data=data,
                directory=root / "user-rules",
                user_rules=user_rules,
                project_ids=project_ids,
            )
        path = root / "sgconfig.yml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        yield OpenedSgconfig(
            path=path, project_data=project_data, pack_selection=selection
        )

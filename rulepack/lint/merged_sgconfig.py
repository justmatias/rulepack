import contextlib
import logging
import tempfile
from collections.abc import Generator
from pathlib import Path
from typing import Any

import yaml

from rulepack.config import ConfigError, PackOverrides, ResolvedConfig, StrictModel
from rulepack.packs.manifest import resolve_inside
from rulepack.packs.sources import Pack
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


def collect_local_check_ids(data: dict[str, Any]) -> set[str]:
    return {
        entry["id"]
        for directory in data.get("ruleDirs", [])
        for path in list_rule_yaml(Path(directory))
        for entry in read_rule_documents(path)
        if isinstance(entry, dict) and isinstance(entry.get("id"), str)
    }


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
            )
    return checks


def select_pack_check_ids(
    checks: dict[str, PackCheck], local_ids: set[str], overrides: PackOverrides
) -> set[str]:
    """The pack checks to run: not disabled, and not replaced by the repo's own."""
    if unknown := (set(overrides.disable) | overrides.severity.keys()) - checks.keys():
        raise ConfigError(
            f"pack_overrides: unknown checks: {', '.join(sorted(unknown))}"
        )
    for check_id in sorted(local_ids & checks.keys()):
        logger.info("lint: the repo's check %s replaces the pack check", check_id)
    return checks.keys() - local_ids - set(overrides.disable)


def write_pack_checks(
    directory: Path,
    checks: dict[str, PackCheck],
    selected: set[str],
    overrides: PackOverrides,
) -> None:
    directory.mkdir()
    for index, check_id in enumerate(sorted(selected)):
        document = dict(checks[check_id].document)
        if check_id in overrides.severity:
            document["severity"] = overrides.severity[check_id]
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


def add_pack_checks(
    data: dict[str, Any],
    directory: Path,
    config: ResolvedConfig,
    packs: list[Pack],
    include_tests: bool,
) -> dict[str, Any]:
    """`data` plus the packs' checks, written to `directory`.

    With `include_tests`, the packs' rule tests too: a scan alone never reads them,
    so a broken test file in a pack cannot block it.
    """
    checks = collect_pack_checks(packs)
    overrides = config.values.pack_overrides
    selected = select_pack_check_ids(checks, collect_local_check_ids(data), overrides)
    write_pack_checks(directory / "rules", checks, selected, overrides)
    merged = {**data, "ruleDirs": [*data.get("ruleDirs", []), str(directory / "rules")]}
    if include_tests:
        write_pack_tests(directory / "tests", checks, selected)
        merged["testConfigs"] = [
            *(data.get("testConfigs") or []),
            {"testDir": str(directory / "tests")},
        ]
    return merged


def add_user_checks(
    data: dict[str, Any], directory: Path, user_rules: Path
) -> dict[str, Any]:
    project_ids = collect_local_check_ids(data)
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


@contextlib.contextmanager
def open_sgconfig(
    config: ResolvedConfig,
    packs: list[Pack],
    *,
    include_tests: bool,
    user_rules: Path | None = None,
) -> Generator[Path | None, None, None]:
    """The ast-grep config lint runs, or None when there are no checks at all.

    Use the repo's sgconfig directly when it is the only source. Otherwise
    assemble a temporary config with the project checks and any user rules.
    """
    values = config.values
    local = find_sgconfig(values.checks_dir)
    if local is not None and not packs and user_rules is None:
        yield local
        return
    data = (
        read_local_sgconfig(local)
        if local
        else build_conventional_sgconfig(
            values.checks_dir, required=config.sources["checks_dir"] != "default"
        )
    )
    if not data and not packs and user_rules is None:
        yield None
        return
    with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
        root = Path(directory)
        if packs:
            data = add_pack_checks(data, root, config, packs, include_tests)
        if user_rules is not None:
            data = add_user_checks(data, root / "user-rules", user_rules)
        path = root / "sgconfig.yml"
        path.write_text(yaml.safe_dump(data), encoding="utf-8")
        yield path

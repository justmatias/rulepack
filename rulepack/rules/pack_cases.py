from collections.abc import Iterator
from pathlib import Path

import yaml

from rulepack.packs import resolve_inside
from rulepack.sgconfig import (
    RuleDocument,
    list_rule_yaml,
    read_rule_documents,
)

from .selection import RuleSelection


def render_pack_tests(selection: RuleSelection) -> list[str]:
    directories_by_source: dict[Path, dict[Path, set[str]]] = {}
    for check_id in selection.selected:
        check = selection.checks[check_id]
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

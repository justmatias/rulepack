from collections.abc import Iterator
from pathlib import Path

from rulepack.packs import resolve_inside
from rulepack.sgconfig import (
    RuleDocument,
    list_rule_yaml,
    read_rule_documents,
)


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

from pathlib import Path

from pydantic import Field

from rulepack.config import CHECKS_DIR_NAME, ConfigError
from rulepack.sgconfig import (
    ChecksRoot,
    RuleDocument,
    Sgconfig,
    list_rule_yaml,
    load_checks_root,
    read_rule_documents,
)
from rulepack.utils import StrictModel

from .manifest import resolve_inside


class SourceChecks(StrictModel):
    checks: dict[str, RuleDocument] = Field(
        description="Every check in the source's rule folders, by ID."
    )
    test_directories: tuple[Path, ...] = Field(
        description="The source's rule test folders, resolved."
    )
    checks_root: ChecksRoot | None = Field(
        description="The source's ast-grep config and where it was read from, if any."
    )


def load_source_checks_root(root: Path) -> ChecksRoot | None:
    """The source's ast-grep config root, found the way `rulepack lint` finds it."""
    checks_dir = resolve_inside(
        root=root, relative=Path(CHECKS_DIR_NAME), field_label=CHECKS_DIR_NAME
    )
    return load_checks_root(
        checks_dir=checks_dir,
        resolve_sgconfig=lambda path: resolve_inside(
            root=root, relative=path, field_label="sgconfig"
        ),
    )


def discover_source_checks(root: Path) -> SourceChecks:
    checks_root = load_source_checks_root(root)
    sgconfig = checks_root.sgconfig if checks_root is not None else Sgconfig()
    test_directories = tuple(
        dict.fromkeys(
            resolve_inside(root=root, relative=directory, field_label="testDir")
            for directory in sgconfig.list_test_directories()
        )
    )
    files = dict.fromkeys(
        resolve_inside(root=root, relative=path, field_label="rule file")
        for directory in sgconfig.rule_directories
        for path in list_rule_yaml(
            resolve_inside(root=root, relative=directory, field_label="ruleDir")
        )
    )
    checks: dict[str, RuleDocument] = {}
    for path in files:
        for document in read_rule_documents(path):
            check_id = document.id
            if check_id in checks:
                raise ConfigError(f"{path}: duplicate check id {check_id!r}")
            checks[check_id] = document
    return SourceChecks(
        checks=checks, test_directories=test_directories, checks_root=checks_root
    )

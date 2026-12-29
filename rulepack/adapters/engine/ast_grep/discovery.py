from collections.abc import Generator
from pathlib import Path

from rulepack.adapters.runtime import resolve_inside
from rulepack.core.errors import ConfigError
from rulepack.core.models.config import CHECKS_DIR_NAME
from rulepack.core.models.packs import SourceChecks
from rulepack.core.models.rules import RuleDocument, RuleTestDocument

from .sgconfig import (
    ChecksRoot,
    Sgconfig,
    list_rule_yaml,
    read_rule_documents,
    read_rule_test_documents,
)


def load_source_checks_root(root: Path) -> ChecksRoot | None:
    """The source's ast-grep config root, found the way `rulepack lint` finds it."""
    checks_dir = resolve_inside(
        root=root, relative=Path(CHECKS_DIR_NAME), field_label=CHECKS_DIR_NAME
    )
    return ChecksRoot.load(
        checks_dir=checks_dir,
        resolve_sgconfig=lambda path: resolve_inside(
            root=root, relative=path, field_label="sgconfig"
        ),
    )


def discover_checks(*, root: Path, checks_root: ChecksRoot | None) -> SourceChecks:
    """The source's checks and rule test folders."""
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
    return SourceChecks(checks=checks, test_directories=test_directories)


def read_source_rule_tests(
    *, root: Path, test_directories: tuple[Path, ...]
) -> Generator[RuleTestDocument, None, None]:
    """Each document of the source's rule tests, read from inside the source."""
    # A file under several test folders is read once.
    paths = dict.fromkeys(
        resolve_inside(root=root, relative=path, field_label="rule test")
        for directory in sorted(test_directories)
        for path in list_rule_yaml(directory)
    )
    for path in paths:
        yield from read_rule_test_documents(path)

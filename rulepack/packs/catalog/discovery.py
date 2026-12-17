from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from rulepack.config import (
    CONFIG_FILE_NAME,
    ConfigError,
    ProjectConfig,
    StrictModel,
    read_toml,
)
from rulepack.sgconfig import (
    RuleDocument,
    Sgconfig,
    list_rule_yaml,
    load_checks_root,
    read_rule_documents,
)

from .manifest import resolve_inside


class SourceChecks(StrictModel):
    checks: dict[str, RuleDocument]
    test_directories: tuple[Path, ...]


def read_source_sgconfig(root: Path) -> Sgconfig:
    """The source's ast-grep config, found the way `rulepack lint` finds it there."""
    config_file = resolve_inside(
        root=root, relative=Path(CONFIG_FILE_NAME), field_label=CONFIG_FILE_NAME
    )
    settings = read_toml(config_file) if config_file.is_file() else {}
    try:
        configured = TypeAdapter(Path | None).validate_python(
            settings.get("checks_dir")
        )
    except ValidationError as error:
        raise ConfigError(f"{config_file}: invalid checks_dir path") from error
    checks_dir = resolve_inside(
        root=root,
        relative=configured or ProjectConfig().checks_dir,
        field_label="checks_dir",
    )
    checks = load_checks_root(
        checks_dir=checks_dir,
        configured="checks_dir" in settings,
        resolve_sgconfig=lambda path: resolve_inside(
            root=root, relative=path, field_label="sgconfig"
        ),
    )
    return checks.sgconfig or Sgconfig()


def discover_source_checks(root: Path) -> SourceChecks:
    sgconfig = read_source_sgconfig(root)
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

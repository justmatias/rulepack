import contextlib
import re
from collections.abc import Generator
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from rulepack.config import ConfigError

# ast-grep reads YAML 1.2, where plain `on` and dates are strings.
AST_GREP_RESOLVERS = {
    initial: [
        (tag, pattern)
        for tag, pattern in resolvers
        if tag not in {"tag:yaml.org,2002:bool", "tag:yaml.org,2002:timestamp"}
    ]
    for initial, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}
for initial in "tTfF":
    AST_GREP_RESOLVERS[initial].append((
        "tag:yaml.org,2002:bool",
        re.compile(r"^(?:true|True|TRUE|false|False|FALSE)$"),
    ))


@contextlib.contextmanager
def open_ast_grep_yaml(path: Path) -> Generator[yaml.SafeLoader, None, None]:
    loader = yaml.SafeLoader(path.read_text(encoding="utf-8"))
    loader.yaml_implicit_resolvers = AST_GREP_RESOLVERS
    try:
        yield loader
    finally:
        loader.dispose()


class RuleDocument(BaseModel):
    id: str = Field(strict=True, min_length=1, description="The ast-grep rule ID.")
    body: dict[object, object] = Field(description="The original YAML mapping.")


def read_rule_documents(path: Path) -> Generator[RuleDocument, None, None]:
    with open_ast_grep_yaml(path) as loader:
        while loader.check_data():
            body = loader.get_data()
            if body is None:
                continue
            try:
                document = RuleDocument.model_validate({
                    "id": body.get("id") if isinstance(body, dict) else None,
                    "body": body,
                })
            except ValidationError as error:
                raise ConfigError(
                    f"{path}: every rule document needs a non-empty string id"
                ) from error
            yield document


def list_rule_yaml(directory: Path) -> list[Path]:
    return sorted(
        path
        for path in directory.rglob("*")
        if path.suffix in {".yml", ".yaml"}
        and not any(part.startswith(".") for part in path.relative_to(directory).parts)
        and path.is_file()
    )


class RuleTestConfig(BaseModel):
    model_config = ConfigDict(extra="allow", validate_by_name=True)

    test_dir: Path = Field(
        validation_alias="testDir",
        serialization_alias="testDir",
        description="A rule test folder.",
    )


class CustomLanguage(BaseModel):
    model_config = ConfigDict(extra="allow", validate_by_name=True)

    library_path: Path | dict[str, Path] = Field(
        validation_alias="libraryPath",
        serialization_alias="libraryPath",
        description="The tree-sitter parser library path or paths by target triple.",
    )

    def resolve_library_path(self, base: Path) -> "CustomLanguage":
        library_path = self.library_path
        resolved = (
            {target: base / path for target, path in library_path.items()}
            if isinstance(library_path, dict)
            else base / library_path
        )
        return self.model_copy(update={"library_path": resolved})


class Sgconfig(BaseModel):
    """The ast-grep config keys rulepack reads; other keys pass through unchanged."""

    model_config = ConfigDict(extra="allow", validate_by_name=True)

    rule_directories: list[Path] = Field(
        default_factory=list,
        validation_alias="ruleDirs",
        serialization_alias="ruleDirs",
        description="Folders of checks.",
    )
    util_directories: list[Path] | None = Field(
        default=None,
        validation_alias="utilDirs",
        serialization_alias="utilDirs",
        description="Folders of utility rules.",
    )
    test_configs: list[RuleTestConfig] | None = Field(
        default=None,
        validation_alias="testConfigs",
        serialization_alias="testConfigs",
        description="Where the rule tests live.",
    )
    custom_languages: dict[str, CustomLanguage] | None = Field(
        default=None,
        validation_alias="customLanguages",
        serialization_alias="customLanguages",
        description="Languages loaded from parsers.",
    )

    def list_test_directories(self) -> list[Path]:
        return [entry.test_dir for entry in self.test_configs or []]

    def resolve_paths(self, base: Path) -> "Sgconfig":
        """A copy whose relative paths start from `base`."""
        update: dict[str, object] = {
            "rule_directories": [base / path for path in self.rule_directories]
        }
        if self.util_directories is not None:
            update["util_directories"] = [base / path for path in self.util_directories]
        if self.test_configs is not None:
            update["test_configs"] = [
                entry.model_copy(update={"test_dir": base / entry.test_dir})
                for entry in self.test_configs
            ]
        if self.custom_languages is not None:
            update["custom_languages"] = {
                name: language.resolve_library_path(base)
                for name, language in self.custom_languages.items()
            }
        return self.model_copy(update=update)

    def add_rule_directory(self, directory: Path) -> "Sgconfig":
        return self.model_copy(
            update={"rule_directories": [*self.rule_directories, directory]}
        )

    def add_test_directory(self, directory: Path) -> "Sgconfig":
        return self.model_copy(
            update={
                "test_configs": [
                    *(self.test_configs or []),
                    RuleTestConfig(test_dir=directory),
                ]
            }
        )

    def dump_yaml(self) -> str:
        return yaml.safe_dump(
            self.model_dump(mode="json", by_alias=True, exclude_unset=True)
        )


def read_sgconfig(path: Path) -> Sgconfig:
    """The ast-grep config at `path`, with paths resolved against its folder."""
    with open_ast_grep_yaml(path) as loader:
        data = loader.get_single_data()
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the ast-grep config must be a mapping")
    try:
        # The file spells keys as ast-grep does, never as Python field names.
        sgconfig = Sgconfig.model_validate(data, by_name=False)
    except ValidationError as error:
        raise ConfigError(f"{path}: {error}") from error
    return sgconfig.resolve_paths(path.parent)


def find_sgconfig(checks_dir: Path) -> Path | None:
    """`<checks_dir>/sgconfig.yml`, when the checks need more than the conventions."""
    path = checks_dir / "sgconfig.yml"
    return path if path.is_file() else None


def load_checks_sgconfig(
    *, checks_dir: Path, sgconfig_path: Path | None, configured: bool
) -> Sgconfig | None:
    """The sgconfig at `sgconfig_path`, else the conventional layout of `checks_dir`.

    The conventional layout keeps checks in `<checks_dir>/rules` and tests in
    `<checks_dir>/rule-tests`. With no `sgconfig_path`, None when there is no
    rules folder, unless `configured`: a `checks_dir` the config sets must hold one.
    """
    if sgconfig_path is not None:
        return read_sgconfig(sgconfig_path)
    rules = checks_dir / "rules"
    if not rules.is_dir():
        if not configured:
            return None
        raise ConfigError(
            f"no checks at {rules} (fix checks_dir in .rulepack.toml, or add "
            "the folder)"
        )
    sgconfig = Sgconfig(rule_directories=[rules])
    tests = checks_dir / "rule-tests"
    return sgconfig.add_test_directory(tests) if tests.is_dir() else sgconfig

import contextlib
import re
import tempfile
from collections.abc import Callable, Generator, Iterable, Iterator
from pathlib import Path
from typing import Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from yaml.constructor import BaseConstructor

from rulepack.errors import ConfigError
from rulepack.utils import StrictModel, describe_validation_error

SGCONFIG_FILE_NAME = "sgconfig.yml"
YamlLoader = yaml.CSafeLoader if yaml.__with_libyaml__ else yaml.SafeLoader
YamlDumper = yaml.CSafeDumper if yaml.__with_libyaml__ else yaml.SafeDumper

# The plain scalars ast-grep does not read as strings. PyYAML's YAML 1.1 set
# differs: it reads `on` as a bool, `1:30` and `012` as ints and merges `<<`.
AST_GREP_SCALARS = (
    ("null", r"~|null|Null|NULL|", ["~", "n", "N", ""]),
    ("bool", r"true|True|TRUE|false|False|FALSE", list("tTfF")),
    (
        "int",
        (
            r"[-+]?(?:0|[1-9](?:_?[0-9])*|0[xX][0-9a-fA-F](?:_?[0-9a-fA-F])*"
            r"|0[oO][0-7](?:_?[0-7])*|0[bB][01](?:_?[01])*)"
        ),
        list("-+0123456789"),
    ),
    (
        "float",
        (
            r"[-+]?(?:(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?"
            r"|\.(?:inf|Inf|INF))|\.(?:nan|NaN|NAN)"
        ),
        list("-+.0123456789"),
    ),
)
AST_GREP_RESOLVERS: dict[str, list[tuple[str, re.Pattern[str]]]] = {}
for name, pattern, initials in AST_GREP_SCALARS:
    resolver = (f"tag:yaml.org,2002:{name}", re.compile(rf"^(?:{pattern})$"))
    for initial in initials:
        AST_GREP_RESOLVERS.setdefault(initial, []).append(resolver)


def construct_ast_grep_int(_: yaml.SafeLoader, node: yaml.Node) -> int:
    return int(str(node.value).replace("_", ""), 0)


AstGrepLoader = type(
    "AstGrepLoader", (YamlLoader,), {"yaml_implicit_resolvers": AST_GREP_RESOLVERS}
)
yaml.add_constructor(
    "tag:yaml.org,2002:int", construct_ast_grep_int, Loader=AstGrepLoader
)
# Writing with the same resolvers quotes every string ast-grep would retype.
AstGrepDumper = type(
    "AstGrepDumper", (YamlDumper,), {"yaml_implicit_resolvers": AST_GREP_RESOLVERS}
)


class YamlReadError(ConfigError):
    """A YAML file that cannot be decoded or parsed."""


@contextlib.contextmanager
def open_ast_grep_yaml(
    path: Path,
) -> Generator[BaseConstructor, None, None]:
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise YamlReadError(f"{path}: expected UTF-8 encoded YAML") from error
    loader = AstGrepLoader(text)
    try:
        yield loader
    except yaml.YAMLError as error:
        raise YamlReadError(f"{path}: {error}") from error
    finally:
        loader.dispose()


def dump_yaml(data: object) -> str:
    return yaml.dump(data, Dumper=AstGrepDumper)


def dump_yaml_all(documents: Iterable[object]) -> str:
    return yaml.dump_all(documents, Dumper=AstGrepDumper)


class RuleDocument(StrictModel):
    id: str = Field(strict=True, min_length=1, description="The ast-grep rule ID.")
    body: dict[object, object] = Field(description="The original YAML mapping.")


class RuleTestDocument(BaseModel):
    """The keys of a rule test document that rulepack reads."""

    id: str = Field(description="The tested rule ID.")
    valid: list[str] | None = Field(
        default=None, description="Code the rule must not match."
    )
    invalid: list[str] | None = Field(
        default=None, description="Code the rule must match."
    )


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


def read_rule_test_documents(path: Path) -> Generator[RuleTestDocument, None, None]:
    for document in read_rule_documents(path):
        try:
            test = RuleTestDocument.model_validate(document.body)
        except ValidationError as error:
            raise ConfigError(f"{path}: {describe_validation_error(error)}") from error
        yield test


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

    def resolve_library_path(self, base: Path) -> Self:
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

    def iter_rule_documents(
        self, *, skip_unreadable: bool = False
    ) -> Iterator[tuple[Path, RuleDocument]]:
        """Each check in the rule folders, with its file."""
        for directory in self.rule_directories:
            for path in list_rule_yaml(directory):
                try:
                    for document in read_rule_documents(path):
                        yield path, document
                except (OSError, YamlReadError):
                    if not skip_unreadable:
                        raise

    def list_test_directories(self) -> list[Path]:
        return [entry.test_dir for entry in self.test_configs or []]

    def resolve_paths(self, base: Path) -> Self:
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

    def add_rule_directory(self, directory: Path) -> Self:
        return self.model_copy(
            update={"rule_directories": [*self.rule_directories, directory]}
        )

    def add_test_directory(self, directory: Path) -> Self:
        return self.model_copy(
            update={
                "test_configs": [
                    *(self.test_configs or []),
                    RuleTestConfig(test_dir=directory),
                ]
            }
        )

    def dump_yaml(self) -> str:
        return dump_yaml(
            self.model_dump(mode="json", by_alias=True, exclude_unset=True)
        )

    @classmethod
    def read(cls, path: Path) -> Self:
        """The ast-grep config at `path`, with paths resolved against its folder."""
        with open_ast_grep_yaml(path) as loader:
            data = loader.get_single_data()
        if data is None:
            data = {}
        if not isinstance(data, dict):
            raise ConfigError(f"{path}: the ast-grep config must be a mapping")
        try:
            # The file spells keys as ast-grep does, never as Python field names.
            sgconfig = cls.model_validate(data, by_name=False)
        except ValidationError as error:
            raise ConfigError(f"{path}: {describe_validation_error(error)}") from error
        return sgconfig.resolve_paths(path.parent)


class ChecksRoot(StrictModel):
    sgconfig_path: Path | None = Field(
        description="The file the sgconfig was read from, if any."
    )
    sgconfig: Sgconfig = Field(
        description="The ast-grep config for the explicit or conventional checks."
    )

    @contextlib.contextmanager
    def open_config(self) -> Generator[Path, None, None]:
        """Yield the explicit sgconfig file, or a temporary one for a rules/ layout."""
        if self.sgconfig_path is not None:
            yield self.sgconfig_path
            return
        with tempfile.TemporaryDirectory(prefix="rulepack-") as directory:
            path = Path(directory) / SGCONFIG_FILE_NAME
            path.write_text(self.sgconfig.dump_yaml(), encoding="utf-8")
            yield path

    @classmethod
    def load(
        cls, *, checks_dir: Path, resolve_sgconfig: Callable[[Path], Path] | None = None
    ) -> Self | None:
        """Prefer sgconfig.yml, falling back to rules/ and optional rule-tests/.

        Resolve a source's sgconfig path before reading it to enforce containment.
        """
        path = checks_dir / SGCONFIG_FILE_NAME
        if path.is_file():
            if resolve_sgconfig is not None:
                path = resolve_sgconfig(path)
            return cls(sgconfig_path=path, sgconfig=Sgconfig.read(path))
        rules = checks_dir / "rules"
        if not rules.is_dir():
            return None
        sgconfig = Sgconfig(rule_directories=[rules])
        tests = checks_dir / "rule-tests"
        if tests.is_dir():
            sgconfig = sgconfig.add_test_directory(tests)
        return cls(sgconfig_path=None, sgconfig=sgconfig)

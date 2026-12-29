import contextlib
from collections.abc import Generator, Iterable
from pathlib import Path

import yaml
from yaml.constructor import BaseConstructor

from rulepack.core.errors import ConfigError

from .scalars import AST_GREP_RESOLVERS

YamlLoader = yaml.CSafeLoader if yaml.__with_libyaml__ else yaml.SafeLoader
YamlDumper = yaml.CSafeDumper if yaml.__with_libyaml__ else yaml.SafeDumper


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
    try:
        loader = AstGrepLoader(text)
        try:
            yield loader
        finally:
            loader.dispose()
    except yaml.YAMLError as error:
        raise YamlReadError(f"{path}: {error}") from error


def dump_yaml(data: object) -> str:
    try:
        return yaml.dump(data, Dumper=AstGrepDumper)
    except yaml.YAMLError as error:
        raise ConfigError(str(error)) from error


def dump_yaml_all(documents: Iterable[object]) -> str:
    try:
        return yaml.dump_all(documents, Dumper=AstGrepDumper)
    except yaml.YAMLError as error:
        raise ConfigError(str(error)) from error

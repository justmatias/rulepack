import contextlib
import re
from collections.abc import Generator
from pathlib import Path
from typing import Any

import yaml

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


def read_rule_documents(path: Path) -> Generator[Any, None, None]:
    with open_ast_grep_yaml(path) as loader:
        while loader.check_node():
            node = loader.get_node()
            if isinstance(node, yaml.MappingNode):
                for key, value in node.value:
                    if (
                        isinstance(key, yaml.ScalarNode)
                        and key.value == "id"
                        and isinstance(value, yaml.ScalarNode)
                        and value.tag != "tag:yaml.org,2002:null"
                    ):
                        value.tag = "tag:yaml.org,2002:str"
            yield loader.construct_document(node)


def list_rule_yaml(directory: Path) -> list[Path]:
    return sorted(
        path
        for path in directory.rglob("*")
        if path.suffix in {".yml", ".yaml"}
        and not any(part.startswith(".") for part in path.relative_to(directory).parts)
        and path.is_file()
    )


def read_sgconfig(path: Path) -> dict[str, Any]:
    with open_ast_grep_yaml(path) as loader:
        data = loader.get_single_data()
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the ast-grep config must be a mapping")
    return data

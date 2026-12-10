import contextlib
import re
from collections.abc import Generator
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, ValidationError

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


def read_sgconfig(path: Path) -> dict[str, Any]:
    with open_ast_grep_yaml(path) as loader:
        data = loader.get_single_data()
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path}: the ast-grep config must be a mapping")
    return data


def find_sgconfig(checks_dir: Path) -> Path | None:
    """`<checks_dir>/sgconfig.yml`, when the checks need more than the conventions."""
    path = checks_dir / "sgconfig.yml"
    return path if path.is_file() else None


def build_conventional_sgconfig(checks_dir: Path, *, required: bool) -> dict[str, Any]:
    """Checks in `<checks_dir>/rules`, tests in `<checks_dir>/rule-tests`, absolute.

    Empty when there is no rules folder, unless `required`: a `checks_dir` the
    config sets must hold one.
    """
    rules = checks_dir / "rules"
    if not rules.is_dir():
        if not required:
            return {}
        raise ConfigError(
            f"no checks at {rules} (fix checks_dir in .rulepack.toml, or add "
            "the folder)"
        )
    data: dict[str, Any] = {"ruleDirs": [str(rules)]}
    tests = checks_dir / "rule-tests"
    if tests.is_dir():
        data["testConfigs"] = [{"testDir": str(tests)}]
    return data

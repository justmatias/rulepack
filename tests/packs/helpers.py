import tomllib
from pathlib import Path

import pytest
from pydantic import BaseModel, Field


def deny_replace(monkeypatch: pytest.MonkeyPatch, destination: str) -> None:
    """Make `Path.replace` fail when it targets `destination`, to interrupt a write."""
    replace = Path.replace

    def deny(self: Path, target: Path) -> Path:
        if Path(target).name == destination:
            raise PermissionError("rename denied")
        return replace(self, target)

    monkeypatch.setattr(Path, "replace", deny)


class UnbuildablePack(BaseModel):
    manifest: str = Field(
        description="A packs.toml whose pack python-core the source cannot build."
    )
    error: str = Field(description="The error every command gives for that pack.")


def read_pin(consumer: Path, source: str = "team") -> dict[str, str]:
    """The source's pin, whose ref must match the one in the config."""
    config = tomllib.loads((consumer / ".rulepack.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((consumer / "rulepack.lock").read_text(encoding="utf-8"))
    pin = lock["sources"][source]
    assert pin["ref"] == config["sources"][source]["ref"]
    return pin


def append_git_sources(*, consumer: Path, url: str, refs: dict[str, str]) -> None:
    """Add a git source at `url` to the consumer's config for each name and ref."""
    with (consumer / ".rulepack.toml").open("a", encoding="utf-8") as stream:
        for name, ref in refs.items():
            stream.write(f'\n[sources.{name}]\ngit = "{url}"\nref = "{ref}"\n')


def clear_selection(consumer: Path) -> None:
    config = consumer / ".rulepack.toml"
    config.write_text(
        config.read_text(encoding="utf-8").replace('"team/python-core"', ""),
        encoding="utf-8",
    )

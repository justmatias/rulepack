import tomllib
from pathlib import Path

from pydantic import BaseModel, Field


class UnbuildablePack(BaseModel):
    manifest: str = Field(
        description="A packs.toml whose pack python-core the source cannot build."
    )
    error: str = Field(description="The error every command gives for that pack.")


class StalledGitScripts(BaseModel):
    stub: Path = Field(description="The script that runs in place of git.")
    child: Path = Field(description="The script of the process the stub starts.")
    child_ready: Path = Field(description="Where the child writes its process id.")
    stub_finished: Path = Field(description="Written only if the stub is not stopped.")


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


def read_selection_files(repository: Path) -> list[bytes]:
    """The config and lock that pack selection writes, as bytes."""
    return [
        (repository / name).read_bytes() for name in (".rulepack.toml", "rulepack.lock")
    ]

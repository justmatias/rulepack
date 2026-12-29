import shutil
import tomllib
from pathlib import Path

from tests.helpers.integration import SAMPLE_CHECKS, write_source


def add_unlisted_check(source_work: Path) -> None:
    shutil.copy(
        SAMPLE_CHECKS / "rules" / "sample-warning.yml", source_work / "lint" / "rules"
    )


def mark_unlisted_check_private(source_work: Path) -> None:
    add_unlisted_check(source_work)
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"]},
        manifest='private = ["sample-warning"]\n',
    )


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

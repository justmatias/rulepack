import subprocess
import tomllib
from pathlib import Path
from typing import Protocol

from tests.rulepack.helpers import init_git_repository, run_git

SAMPLE_REPOSITORY = Path(__file__).resolve().parents[2] / "fixtures"
SAMPLE_CHECKS = SAMPLE_REPOSITORY / "lint"
SAMPLE_ERROR = SAMPLE_REPOSITORY / "invalid" / "sample_error.py"


def write_consumer(repository: Path, source_settings: str) -> None:
    repository.mkdir()
    (repository / "target.py").write_bytes(SAMPLE_ERROR.read_bytes())
    (repository / ".rulepack.toml").write_text(
        'packs = ["team/python-core"]\n\n[sources.team]\n' + source_settings,
        encoding="utf-8",
    )


def write_source(root: Path, packs: dict[str, list[str]], manifest: str = "") -> None:
    """A source folder: a packs.toml and the sample checks and tests it lists."""
    (root / "lint" / "rules").mkdir(parents=True, exist_ok=True)
    (root / "lint" / "rule-tests").mkdir(parents=True, exist_ok=True)
    tables = "".join(
        f"\n[packs.{name}]\nchecks = {checks!r}\n".replace("'", '"')
        for name, checks in packs.items()
    )
    (root / "packs.toml").write_text(manifest + tables, encoding="utf-8")
    for check in {check for checks in packs.values() for check in checks}:
        (root / "lint" / "rules" / f"{check}.yml").write_bytes(
            (SAMPLE_CHECKS / "rules" / f"{check}.yml").read_bytes()
        )
        test = SAMPLE_CHECKS / "rule-tests" / f"{check}-test.yml"
        if test.is_file():
            (root / "lint" / "rule-tests" / test.name).write_bytes(test.read_bytes())


def publish_source(work: Path, bare: Path) -> str:
    """Commit the work folder and push it to a bare repo; return the bare repo's URL."""
    if not (work / ".git").exists():
        init_git_repository(work)
        subprocess.run(
            ["git", "clone", "--quiet", "--bare", str(work), str(bare)], check=True
        )
        run_git(bare, "config", "uploadpack.allowFilter", "true")
        run_git(work, "remote", "add", "origin", str(bare))
    else:
        run_git(work, "add", "--all")
        run_git(work, "commit", "--quiet", "-m", "change")
        run_git(work, "push", "--quiet", "origin", "main")
    return bare.as_uri()


def read_head_commit(repository: Path) -> str:
    return run_git(repository, "rev-parse", "HEAD").strip()


def read_pin(consumer: Path, source: str = "team") -> dict[str, str]:
    """The source's pin, whose ref must match the one in the config."""
    config = tomllib.loads((consumer / ".rulepack.toml").read_text(encoding="utf-8"))
    lock = tomllib.loads((consumer / "rulepack.lock").read_text(encoding="utf-8"))
    pin = lock["sources"][source]
    assert pin["ref"] == config["sources"][source]["ref"]
    return pin


class ScanRepository(Protocol):
    def __call__(self, repository: Path, *arguments: str) -> tuple[int, dict]: ...


class PublishTag(Protocol):
    def __call__(self, tag: str) -> str: ...


class LockAtRef(Protocol):
    def __call__(self, ref: str) -> None: ...


class ReadProjectFiles(Protocol):
    def __call__(self) -> list[bytes]: ...


class RunUpgrade(Protocol):
    def __call__(self, *arguments: str) -> subprocess.CompletedProcess[str]: ...


class LintSourcePacks(Protocol):
    def __call__(self) -> tuple[int, dict]: ...

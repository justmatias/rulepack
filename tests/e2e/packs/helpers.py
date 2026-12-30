import tomllib
from dataclasses import dataclass
from pathlib import Path
from unittest.mock import MagicMock

from pydantic import BaseModel

from tests.e2e.helpers import CliProject
from tests.helpers.integration import (
    publish_source,
    read_head_commit,
    run_git,
    write_source,
)

CREDENTIAL_URL = "https://user:TOKEN@example.invalid/repo.git"


class UnbuildablePack(BaseModel):
    manifest: str
    error: str


@dataclass(frozen=True)
class PackProject(CliProject):
    def set_ref(self, ref: str) -> None:
        self.replace_text(
            relative=".rulepack.toml", old='ref = "main"', new=f'ref = "{ref}"'
        )

    def lock_at_ref(self, ref: str) -> None:
        self.set_ref(ref)
        completed = self.run("packs", "lock")
        assert completed.returncode == 0, completed.stderr

    def read_pin(self, source: str = "team") -> dict[str, str]:
        config = tomllib.loads(self.read_text(".rulepack.toml"))
        lock = tomllib.loads(self.read_text("rulepack.lock"))
        pin = lock["sources"][source]
        assert pin["ref"] == config["sources"][source]["ref"]
        return pin

    def append_git_sources(self, *, url: str, refs: dict[str, str]) -> None:
        additions = "".join(
            f'\n[sources.{name}]\ngit = "{url}"\nref = "{ref}"\n'
            for name, ref in refs.items()
        )
        self.append_text(".rulepack.toml", additions)


def assert_lock_read_once(lock_file: Path, read_text_spy: MagicMock) -> None:
    lock_reads = [
        call.args[0]
        for call in read_text_spy.call_args_list
        if call.args[0] == lock_file
    ]
    assert lock_reads == [lock_file]


@dataclass(frozen=True)
class PackSource:
    work: Path
    bare: Path
    url: str

    @property
    def head(self) -> str:
        return read_head_commit(self.work)

    def publish_file(self, relative: str, content: str) -> str:
        target = self.work / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        publish_source(self.work, self.bare)
        return self.head

    def publish_manifest(self, manifest: str) -> str:
        write_source(root=self.work, packs={}, manifest=manifest)
        publish_source(self.work, self.bare)
        return self.head

    def publish_tags(self, *tags: str) -> dict[str, str]:
        for tag in tags:
            run_git(self.work, "commit", "--quiet", "--allow-empty", "-m", tag)
            run_git(self.work, "tag", "--force", tag)
        run_git(self.work, "push", "--quiet", "--force", "origin", "main", *tags)
        commits = run_git(self.work, "rev-parse", *tags).splitlines()
        return dict(zip(tags, commits, strict=True))

    def push_branch(self, branch: str) -> None:
        run_git(self.work, "push", "--quiet", "origin", f"HEAD:refs/heads/{branch}")

    def push_annotated_tag(self, tag: str) -> str:
        run_git(self.work, "tag", "--annotate", tag, "-m", tag)
        run_git(self.work, "push", "--quiet", "origin", tag)
        return run_git(self.work, "rev-parse", tag).strip()

    def rewrite_history(self) -> None:
        run_git(self.work, "checkout", "--quiet", "--orphan", "rewritten")
        run_git(self.work, "commit", "--quiet", "-m", "rewritten")
        run_git(self.work, "push", "--quiet", "--force", "origin", "rewritten:main")
        run_git(self.bare, "config", "pack.allowPackReuse", "false")

import hashlib
import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from os import devnull
from pathlib import Path

import pytest
from polyfactory.factories.pydantic_factory import ModelFactory
from polyfactory.fields import PostGenerated
from polyfactory.pytest_plugin import register_fixture
from pydantic import Field

from rulepack.adapters.engine import AstGrepEngine, Sgconfig
from rulepack.adapters.engine.fake import (
    FakeLoadedChecks,
    FakeLoadedSourceChecks,
    FakePreparedScanner,
    FakeRuleEngine,
)
from rulepack.adapters.runtime import load_settings, measure_phase
from rulepack.adapters.storage import FilesystemCatalogStore
from rulepack.adapters.vcs import GitSourceAdapter, GitWorkspaceAdapter
from rulepack.core.errors import ToolNotFoundError
from rulepack.core.models.lint import (
    Finding,
    JsonScanFindings,
    TextScanResult,
)
from rulepack.core.models.packs import LockEntry, SourceChecks
from rulepack.core.models.rules import PackCheck
from rulepack.core.packs import SourceLocker
from rulepack.core.ports import (
    LintPorts,
    PackPorts,
    RuleEngine,
    SourceCatalogStore,
    SourceVcs,
    WorkspaceVcs,
)
from rulepack.core.shared import StrictModel
from rulepack.core.verify import check_source_packs
from tests.core.packs import UnbuildablePack
from tests.helpers.integration import (
    PROJECT_STORE,
    SAMPLE_REPOSITORY,
    add_unlisted_check,
    init_git_repository,
    make_git_repository,
    publish_source,
    read_head_commit,
    run_git,
    write_broken_rule,
    write_config_file,
    write_consumer,
    write_source,
    write_user_rule,
)
from tests.helpers.pure import build_rule_document, find_git_maintenance_locks_to_ignore

SAMPLE_PACKS = {"python-core": ["sample-error"]}


class LockedSourceTemplate(StrictModel):
    url: str = Field(description="Bare repository URI used when locking the template.")
    lock_text: str = Field(description="Template rulepack.lock content.")
    source_cache: Path = Field(
        description="Cached clone.git and extracted commit folder."
    )


@register_fixture
class FindingFactory(ModelFactory[Finding]):
    file = "src/service.py"
    severity = "warning"
    line = 1
    column = 1
    end_line = PostGenerated(lambda _name, values: values["line"])
    end_column = 9


@register_fixture
class LockEntryFactory(ModelFactory[LockEntry]):
    ref = "main"


@pytest.fixture(autouse=True)
def _seed_factories() -> None:
    """Give a test the same generated values alone, in a full run and on any worker."""
    ModelFactory.seed_random(0)


@pytest.fixture(scope="session")
def sample_repository() -> Path:
    return SAMPLE_REPOSITORY


@pytest.fixture
def repository_root() -> Path:
    return Path(__file__).resolve().parents[1]


@pytest.fixture
def git_repository(tmp_path: Path) -> Path:
    return make_git_repository(tmp_path / "repository")


@pytest.fixture
def write_config(git_repository: Path) -> Callable[..., Path]:
    def write(content: str, name: str = ".rulepack.toml") -> Path:
        return write_config_file(repository=git_repository, content=content, name=name)

    return write


@pytest.fixture
def _time_out_subprocess(monkeypatch: pytest.MonkeyPatch) -> None:
    """Make every subprocess time out, reporting no time left as POSIX can."""

    def time_out(command: list[str], **_kwargs: object) -> object:
        raise subprocess.TimeoutExpired(command, 0)

    monkeypatch.setattr(subprocess, "run", time_out)


@pytest.fixture
def _patch_rename_to_fail(monkeypatch: pytest.MonkeyPatch) -> None:
    def deny(_pending: Path, _destination: Path) -> Path:
        raise PermissionError("rename denied")

    monkeypatch.setattr(Path, "replace", deny)


@pytest.fixture
def _hide_ast_grep(monkeypatch: pytest.MonkeyPatch) -> None:
    def raise_not_found(name: str) -> str:
        raise ToolNotFoundError(f"'{name}' was not found")

    for module in ("inspection", "rule_tests", "scan"):
        monkeypatch.setattr(
            f"rulepack.adapters.engine.ast_grep.{module}.locate_tool", raise_not_found
        )


@pytest.fixture
def commit() -> Callable[..., None]:
    def run(repository: Path, message: str = "change") -> None:
        run_git(repository, "add", "--all")
        run_git(repository, "commit", "--quiet", "-m", message)

    return run


@pytest.fixture(scope="session")
def committed_lint_repository(
    sample_repository: Path, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    repository = tmp_path_factory.mktemp("lint-template") / "repository"
    shutil.copytree(
        sample_repository, repository, ignore=shutil.ignore_patterns("__pycache__")
    )
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("GIT_CONFIG_GLOBAL", devnull)
        return init_git_repository(repository)


@pytest.fixture
def lint_sandbox_path(tmp_path: Path) -> Path:
    return tmp_path / "sandbox"


@pytest.fixture
def _copy_lint_sandbox(
    committed_lint_repository: Path, lint_sandbox_path: Path
) -> None:
    shutil.copytree(
        committed_lint_repository,
        lint_sandbox_path,
        ignore=find_git_maintenance_locks_to_ignore,
    )


@pytest.fixture
def lint_sandbox(lint_sandbox_path: Path, _copy_lint_sandbox: None) -> Path:
    return lint_sandbox_path


@pytest.fixture
def bare_except_source() -> str:
    return "try:\n    value = 1\nexcept:\n    raise\n"


@pytest.fixture
def violating_target(lint_sandbox: Path) -> Path:
    return lint_sandbox / "target.py"


@pytest.fixture
def _write_violating_target(violating_target: Path, bare_except_source: str) -> None:
    violating_target.write_text(bare_except_source, encoding="utf-8")


@pytest.fixture
def tool_directory(tmp_path: Path) -> Path:
    return tmp_path / "bin"


@pytest.fixture
def _patch_tool_directories(
    *, tmp_path: Path, tool_directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Keep PATH separate from the empty bundled tool directories."""
    tool_directory.mkdir()
    monkeypatch.setenv("PATH", str(tool_directory))
    monkeypatch.setattr("sysconfig.get_path", lambda _name: str(tmp_path))
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python"))


@pytest.fixture(autouse=True)
def _clear_cached_settings() -> None:
    load_settings.cache_clear()


@pytest.fixture(params=["0", "soon"], ids=["zero", "not-a-number"])
def _set_invalid_git_timeout(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("RULEPACK_GIT_TIMEOUT", request.param)


@pytest.fixture
def cache_home(tmp_path: Path) -> Path:
    return tmp_path / "cache"


@pytest.fixture(autouse=True)
def _isolate_cache(cache_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache_home))


@pytest.fixture
def user_home(tmp_path: Path) -> Path:
    return tmp_path / "home"


@pytest.fixture(autouse=True)
def _isolate_user_home(user_home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(user_home))


@pytest.fixture(autouse=True)
def _keep_git_off_the_network(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_ALLOW_PROTOCOL", "file")


@pytest.fixture
def cache_directory(cache_home: Path) -> Path:
    return cache_home / "rulepack" / "sources"


@pytest.fixture
def catalog_directory(cache_directory: Path) -> Path:
    return cache_directory.parent / "catalogs"


@pytest.fixture
def list_catalog_entries(catalog_directory: Path) -> Callable[[], list[Path]]:
    return lambda: sorted(catalog_directory.glob("*.json"))


@pytest.fixture(scope="session")
def published_source_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    template = tmp_path_factory.mktemp("published-source")
    work = template / "source"
    bare = template / "source.git"
    write_source(root=work, packs=SAMPLE_PACKS)
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("GIT_CONFIG_GLOBAL", devnull)
        publish_source(work, bare)
        run_git(work, "remote", "set-url", "origin", "../source.git")
        run_git(bare, "remote", "remove", "origin")
    return template


@pytest.fixture
def source_work(tmp_path: Path) -> Path:
    work = tmp_path / "source"
    write_source(root=work, packs=SAMPLE_PACKS)
    return work


@pytest.fixture(params=["bad/name", ""], ids=["slash", "empty"])
def bad_pack_name(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def _write_invalid_pack_manifest(source_work: Path, bad_pack_name: str) -> None:
    (source_work / "packs.toml").write_text(
        f'[packs."{bad_pack_name}"]\nchecks = []\n', encoding="utf-8"
    )


@pytest.fixture
def source_url(source_work: Path, published_source_template: Path) -> str:
    shutil.copytree(published_source_template / "source" / ".git", source_work / ".git")
    bare = shutil.copytree(
        published_source_template / "source.git", source_work.with_suffix(".git")
    )
    return bare.as_uri()


@pytest.fixture
def escaping_symlink_commit(
    *,
    source_url: str,  # pylint: disable=unused-argument  # the source is published first
    source_work: Path,
) -> str:
    """Publish a commit with a symlink that points outside it; return its ID."""
    target = source_work / "link-target"
    target.write_bytes(b"../outside")
    blob = run_git(source_work, "hash-object", "-w", target.name).strip()
    target.unlink()
    # Written to the index directly, so no OS symlink privilege is needed.
    entry = f"120000,{blob},escape"
    run_git(source_work, "update-index", "--add", "--cacheinfo", entry)
    run_git(source_work, "commit", "--quiet", "-m", "add an escaping symlink")
    run_git(source_work, "push", "--quiet", "origin", "main")
    return read_head_commit(source_work)


@pytest.fixture
def fresh_repository(tmp_path: Path) -> Path:
    repository = tmp_path / "fresh"
    repository.mkdir()
    return init_git_repository(repository)


@pytest.fixture
def feature_repository(tmp_path: Path) -> Path:
    """A real git repo with a.py, b.py and notes.txt on main, checked out on feature."""
    repository = tmp_path / "feature"
    repository.mkdir()
    for name in ("a.py", "b.py", "notes.txt"):
        (repository / name).write_text("x = 1\n", encoding="utf-8")
    init_git_repository(repository)
    run_git(repository, "checkout", "--quiet", "-b", "feature")
    return repository


@pytest.fixture
def consumer(tmp_path: Path, source_url: str) -> Path:
    """A git repo with a bare except, selecting team/python-core from a git source."""
    repository = tmp_path / "consumer"
    write_consumer(repository, f'git = "{source_url}"\nref = "main"\n')
    return init_git_repository(repository)


@pytest.fixture
def workspace_vcs() -> WorkspaceVcs:
    return GitWorkspaceAdapter()


@pytest.fixture
def source_vcs() -> SourceVcs:
    return GitSourceAdapter()


@pytest.fixture
def rule_engine() -> RuleEngine:
    return AstGrepEngine()


@pytest.fixture
def catalog_store(rule_engine: RuleEngine) -> SourceCatalogStore:
    return FilesystemCatalogStore(load_engine=lambda: rule_engine)


@pytest.fixture
def pack_ports(source_vcs: SourceVcs, catalog_store: SourceCatalogStore) -> PackPorts:
    return PackPorts(projects=PROJECT_STORE, sources=source_vcs, catalogs=catalog_store)


@pytest.fixture
def lint_ports(
    *, pack_ports: PackPorts, workspace_vcs: WorkspaceVcs, rule_engine: RuleEngine
) -> LintPorts:
    return LintPorts(
        packs=pack_ports,
        vcs=workspace_vcs,
        engine=rule_engine,
        observe_phase=measure_phase,
    )


@pytest.fixture
def fake_scanner() -> FakePreparedScanner:
    """A scanner that finds nothing and loads no check."""
    return FakePreparedScanner(
        text=TextScanResult(ok=True, stdout="", stderr=""),
        json=JsonScanFindings(findings=[]),
        severities={},
    )


@pytest.fixture
def fake_project(fake_scanner: FakePreparedScanner) -> FakeLoadedChecks:
    return FakeLoadedChecks(documents=(), scanner=fake_scanner)


@pytest.fixture
def fake_source() -> FakeLoadedSourceChecks:
    return FakeLoadedSourceChecks(
        discovered=SourceChecks(checks={}, test_directories=()),
        rule_tests=[],
    )


@pytest.fixture
def fake_engine(
    fake_project: FakeLoadedChecks, fake_source: FakeLoadedSourceChecks
) -> FakeRuleEngine:
    return FakeRuleEngine(project=fake_project, source=fake_source)


@pytest.fixture
def lock_project(pack_ports: PackPorts) -> Callable[[Path], None]:
    def lock(project: Path) -> None:
        SourceLocker(
            config=PROJECT_STORE.resolve_config(start=project), ports=pack_ports
        ).lock()

    return lock


@pytest.fixture(scope="session")
def locked_source_template(
    published_source_template: Path, tmp_path_factory: pytest.TempPathFactory
) -> LockedSourceTemplate:
    template = tmp_path_factory.mktemp("locked-source")
    cache = template / "cache"
    url = (published_source_template / "source.git").as_uri()
    project = template / "consumer"
    write_consumer(project, f'git = "{url}"\nref = "main"\n')
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("XDG_CACHE_HOME", str(cache))
        environment.setenv("GIT_CONFIG_GLOBAL", devnull)
        environment.setenv("GIT_ALLOW_PROTOCOL", "file")
        ports = PackPorts(
            projects=PROJECT_STORE,
            sources=GitSourceAdapter(),
            catalogs=FilesystemCatalogStore(load_engine=AstGrepEngine),
        )
        SourceLocker(
            config=PROJECT_STORE.resolve_config(start=project), ports=ports
        ).lock()
    lock_text = (project / "rulepack.lock").read_text(encoding="utf-8")
    [source_cache] = (cache / "rulepack" / "sources").iterdir()
    return LockedSourceTemplate(url=url, lock_text=lock_text, source_cache=source_cache)


@pytest.fixture
def locked_consumer(
    *,
    consumer: Path,
    source_url: str,
    cache_directory: Path,
    locked_source_template: LockedSourceTemplate,
) -> Path:
    key = hashlib.sha256(source_url.encode()).hexdigest()[:16]
    destination = shutil.copytree(
        locked_source_template.source_cache,
        cache_directory / key,
        ignore=find_git_maintenance_locks_to_ignore,
    )
    git_config = destination / "clone.git" / "config"
    git_config.write_text(
        git_config.read_text(encoding="utf-8").replace(
            locked_source_template.url, source_url
        ),
        encoding="utf-8",
    )
    (consumer / "rulepack.lock").write_text(
        locked_source_template.lock_text.replace(
            locked_source_template.url, source_url
        ),
        encoding="utf-8",
    )
    return consumer


@pytest.fixture
def lock_text(locked_consumer: Path) -> str:
    return (locked_consumer / "rulepack.lock").read_text(encoding="utf-8")


@pytest.fixture
def path_consumer(tmp_path: Path, source_work: Path) -> Path:
    """A folder, not a git repo, selecting team/python-core from a path source."""
    repository = tmp_path / "local"
    write_consumer(repository, f'path = "{source_work.as_posix()}"\n')
    return repository


@pytest.fixture
def append_config(locked_consumer: Path) -> Callable[[str], None]:
    def append(text: str) -> None:
        config = locked_consumer / ".rulepack.toml"
        config.write_text(config.read_text(encoding="utf-8") + text, encoding="utf-8")

    return append


@pytest.fixture
def _remove_manifest(source_work: Path) -> None:
    (source_work / "packs.toml").unlink()


@pytest.fixture
def _write_scan_exclude_config(write_config: Callable[..., Path]) -> None:
    write_config('[scan]\nexclude = ["generated/**"]\n')


@pytest.fixture
def _write_path_source_config(write_config: Callable[..., Path]) -> None:
    write_config('[sources.team]\npath = "packs/team"\n')


@pytest.fixture
def read_project_files(consumer: Path) -> Callable[[], list[bytes]]:
    def read() -> list[bytes]:
        return [
            (consumer / name).read_bytes()
            for name in (".rulepack.toml", "rulepack.lock")
        ]

    return read


BROKEN_LISTED_PACKS = [
    pytest.param(
        UnbuildablePack(
            manifest='[packs.python-core]\nchecks = ["sample-error", "typo-check"]\n',
            error="pack 'team/python-core' is missing check 'typo-check'",
        ),
        id="missing-check",
    ),
    pytest.param(
        UnbuildablePack(
            manifest='[packs.python-core]\nchecks = ["sample-error", "sample-error"]\n',
            error="pack 'team/python-core' lists check 'sample-error' twice",
        ),
        id="repeated-check",
    ),
]


@pytest.fixture(
    params=[
        pytest.param(
            UnbuildablePack(
                manifest='[packs.renamed]\nchecks = ["sample-error"]\n',
                error="source 'team' has no pack 'python-core'",
            ),
            id="missing-pack",
        ),
        *BROKEN_LISTED_PACKS,
    ]
)
def unbuildable_pack(request: pytest.FixtureRequest) -> UnbuildablePack:
    return request.param


@pytest.fixture
def publish_manifest(
    *,
    tmp_path: Path,
    source_work: Path,
    source_url: str,  # pylint: disable=unused-argument  # the remote exists first
) -> Callable[[str], str]:
    """Push a source commit whose packs.toml is `manifest`; return the commit."""

    def publish(manifest: str) -> str:
        write_source(root=source_work, packs={}, manifest=manifest)
        publish_source(source_work, tmp_path / "source.git")
        return read_head_commit(source_work)

    return publish


@pytest.fixture
def lock_file(consumer: Path) -> Path:
    return consumer / "rulepack.lock"


@pytest.fixture
def git_trace(tmp_path: Path) -> Path:
    return tmp_path / "git.trace"


@pytest.fixture
def frozen_clock() -> Callable[[], float]:
    """A monotonic clock fixed at 100 seconds."""
    return lambda: 100.0


@pytest.fixture
def _write_local_check_with_pack_id(locked_consumer: Path) -> None:
    """The repo's own sample-error, which never matches."""
    checks = locked_consumer / "lint"
    (checks / "rules").mkdir(parents=True)
    (checks / "sgconfig.yml").write_text("ruleDirs: [rules]\n", encoding="utf-8")
    (checks / "rules" / "local.yml").write_text(
        "id: sample-error\nlanguage: Python\nseverity: error\n"
        "message: Local rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )


@pytest.fixture
def _write_user_rules(user_home: Path) -> None:
    """A personal rule and one that reuses the pack's sample-error id."""
    for rule_id in ("personal-error", "sample-error"):
        write_user_rule(user_home=user_home, rule_id=rule_id)


@pytest.fixture
def invalid_rule_path(tmp_path: Path) -> Path:
    return tmp_path / "lint" / "rules" / "invalid.yml"


@pytest.fixture
def _write_invalid_rule(
    invalid_rule_path: Path, request: pytest.FixtureRequest
) -> None:
    invalid_rule_path.parent.mkdir(parents=True)
    invalid_rule_path.write_text(request.param, encoding="utf-8")


@pytest.fixture
def _write_non_utf8_rule(invalid_rule_path: Path) -> None:
    invalid_rule_path.parent.mkdir(parents=True)
    invalid_rule_path.write_bytes(b"id: caf\xe9\n")


@pytest.fixture(params=["project", "pack", "pack-test", "user"])
def read_rules(
    *,
    request: pytest.FixtureRequest,
    tmp_path: Path,
    invalid_rule_path: Path,
    rule_engine: RuleEngine,
    catalog_store: SourceCatalogStore,
) -> Callable[[], object]:
    """Reads the rule folder the way one of rulepack's rule readers does."""
    rules = invalid_rule_path.parent

    def check_pack_tests() -> object:
        (tmp_path / "packs.toml").touch()
        (rules.parent / "sgconfig.yml").write_text(
            "ruleDirs: []\ntestConfigs: [{testDir: rules}]\n", encoding="utf-8"
        )
        return check_source_packs(
            root=tmp_path, catalogs=catalog_store, engine=rule_engine
        )

    readers = {
        "project": lambda: list(
            Sgconfig(rule_directories=[rules]).iter_rule_documents()
        ),
        "pack": lambda: rule_engine.discover_source_checks(root=tmp_path),
        "pack-test": check_pack_tests,
        "user": lambda: rule_engine.read_user_checks(rules),
    }
    return readers[request.param]


@pytest.fixture
def _nest_rule_test_folders(source_work: Path) -> None:
    """Move one rule test into a test folder that sits inside another."""
    checks = source_work / "lint"
    nested = checks / "rule-tests" / "nested"
    nested.mkdir()
    (checks / "rule-tests" / "sample-error-test.yml").rename(
        nested / "sample-error-test.yml"
    )
    (checks / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\ntestConfigs:\n"
        "  - testDir: rule-tests\n  - testDir: rule-tests/nested\n",
        encoding="utf-8",
    )


@pytest.fixture
def _stub_silent_rule_test_crash(monkeypatch: pytest.MonkeyPatch) -> None:
    completed = subprocess.CompletedProcess(["ast-grep"], 3221225781, "", "")
    monkeypatch.setattr(
        "rulepack.adapters.engine.ast_grep.rule_tests.run_tool", lambda **_: completed
    )


@pytest.fixture
def pack_checks() -> Callable[..., dict[str, PackCheck]]:
    """Builds pack checks with the given IDs, all from one source."""

    def build(*check_ids: str) -> dict[str, PackCheck]:
        return {
            check_id: PackCheck(
                pack="team/core",
                document=build_rule_document(check_id),
                commit=None,
            )
            for check_id in check_ids
        }

    return build


@pytest.fixture
def write_hook_file() -> Callable[[Path, object], None]:
    """Write a document as JSON, or a string as-is, creating parent folders."""

    def write(path: Path, document: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = document if isinstance(document, str) else json.dumps(document)
        path.write_text(text, encoding="utf-8")

    return write


@pytest.fixture
def _hide_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Leave no `git` on PATH, so launching it fails."""
    empty = tmp_path / "no-git"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))


@pytest.fixture
def _make_ast_grep_unlaunchable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resolve ast-grep to a folder, which the operating system refuses to run."""
    unlaunchable = tmp_path / "unlaunchable-ast-grep"
    unlaunchable.mkdir()
    for module in ("inspection", "rule_tests", "scan"):
        monkeypatch.setattr(
            f"rulepack.adapters.engine.ast_grep.{module}.locate_tool",
            lambda _name: str(unlaunchable),
        )


@pytest.fixture
def repository_with_shared_id(
    locked_consumer: Path, _write_local_check_with_pack_id: None
) -> Path:
    """The repo `_cause_ast_grep_error` breaks; the CLI tests override it."""
    return locked_consumer


@pytest.fixture(
    params=["broken.yml", "'ast-grep' was not found"],
    ids=["broken-rule", "missing-ast-grep"],
)
def ast_grep_error(request: pytest.FixtureRequest) -> str:
    return request.param


@pytest.fixture
def _cause_ast_grep_error(
    *,
    request: pytest.FixtureRequest,
    ast_grep_error: str,
    repository_with_shared_id: Path,
) -> None:
    if ast_grep_error == "broken.yml":
        write_broken_rule(repository_with_shared_id)
    else:
        request.getfixturevalue("_hide_ast_grep")


@pytest.fixture
def _add_unlisted_check(source_work: Path) -> None:
    add_unlisted_check(source_work)


@pytest.fixture
def write_rule(git_repository: Path) -> Callable[..., None]:
    """Write one file to the repo's lint/rules folder."""

    def write(content: str, name: str = "sample.yml") -> None:
        rules = git_repository / "lint" / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / name).write_text(content, encoding="utf-8")

    return write

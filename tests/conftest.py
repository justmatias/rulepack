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

from rulepack.adapters.engine import AstGrepEngine
from rulepack.adapters.runtime import load_settings
from rulepack.adapters.storage import FilesystemCatalogStore
from rulepack.adapters.vcs import GitSourceVcs, GitWorkspaceVcs
from rulepack.core.errors import ToolNotFoundError
from rulepack.core.models.lint import Finding
from rulepack.core.models.packs import LockEntry
from rulepack.core.packs import SourceLocker
from rulepack.core.ports import (
    PackDeps,
    RuleEngine,
    SourceCatalogStore,
    SourceVcs,
    WorkspaceVcs,
)
from tests.core.packs import UnbuildablePack
from tests.helpers.integration import (
    PROJECT_STORE,
    SAMPLE_REPOSITORY,
    add_unlisted_check,
    init_git_repository,
    make_git_repository,
    publish_source,
    run_git,
    write_broken_rule,
    write_config_file,
    write_consumer,
    write_local_check_with_pack_id,
    write_source,
    write_user_rule,
)
from tests.helpers.pure import find_git_maintenance_locks_to_ignore

SAMPLE_PACKS = {"python-core": ["sample-error"]}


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


@pytest.fixture(scope="session")
def fresh_repository_template(tmp_path_factory: pytest.TempPathFactory) -> Path:
    repository = tmp_path_factory.mktemp("fresh-template") / "repository"
    repository.mkdir()
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("GIT_CONFIG_GLOBAL", devnull)
        return init_git_repository(repository)


@pytest.fixture
def fresh_repository(tmp_path: Path, fresh_repository_template: Path) -> Path:
    return shutil.copytree(
        fresh_repository_template,
        tmp_path / "fresh",
        ignore=find_git_maintenance_locks_to_ignore,
    )


@pytest.fixture
def consumer(
    *, tmp_path: Path, source_url: str, fresh_repository_template: Path
) -> Path:
    repository = shutil.copytree(
        fresh_repository_template,
        tmp_path / "consumer",
        ignore=find_git_maintenance_locks_to_ignore,
    )
    write_consumer(repository, f'git = "{source_url}"\nref = "main"\n')
    run_git(repository, "add", "--all")
    run_git(repository, "commit", "--amend", "--quiet", "-m", "initial")
    return repository


@pytest.fixture
def workspace_vcs() -> WorkspaceVcs:
    return GitWorkspaceVcs()


@pytest.fixture
def source_vcs() -> SourceVcs:
    return GitSourceVcs()


@pytest.fixture
def rule_engine() -> RuleEngine:
    return AstGrepEngine()


@pytest.fixture
def catalog_store(rule_engine: RuleEngine) -> SourceCatalogStore:
    return FilesystemCatalogStore(load_engine=lambda: rule_engine)


@pytest.fixture
def pack_deps(source_vcs: SourceVcs, catalog_store: SourceCatalogStore) -> PackDeps:
    return PackDeps(projects=PROJECT_STORE, sources=source_vcs, catalogs=catalog_store)


@pytest.fixture
def lock_project(pack_deps: PackDeps) -> Callable[[Path], None]:
    def lock(project: Path) -> None:
        SourceLocker(
            config=PROJECT_STORE.resolve_config(start=project), deps=pack_deps
        ).lock()

    return lock


@pytest.fixture
def locked_consumer(consumer: Path, lock_project: Callable[[Path], None]) -> Path:
    lock_project(consumer)
    return consumer


@pytest.fixture
def path_consumer(tmp_path: Path, source_work: Path) -> Path:
    repository = tmp_path / "local"
    write_consumer(repository, f'path = "{source_work.as_posix()}"\n')
    return repository


@pytest.fixture
def _remove_manifest(source_work: Path) -> None:
    (source_work / "packs.toml").unlink()


@pytest.fixture
def _write_scan_exclude_config(write_config: Callable[..., Path]) -> None:
    write_config('[scan]\nexclude = ["generated/**"]\n')


@pytest.fixture
def _write_path_source_config(write_config: Callable[..., Path]) -> None:
    write_config('[sources.team]\npath = "packs/team"\n')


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
def lock_file(consumer: Path) -> Path:
    return consumer / "rulepack.lock"


@pytest.fixture
def git_trace(tmp_path: Path) -> Path:
    return tmp_path / "git.trace"


@pytest.fixture
def _trace_git(git_trace: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_TRACE", str(git_trace))


@pytest.fixture
def frozen_clock() -> Callable[[], float]:
    return lambda: 100.0


@pytest.fixture
def _write_local_check_with_pack_id(locked_consumer: Path) -> None:
    write_local_check_with_pack_id(locked_consumer)


@pytest.fixture
def _write_user_rules(user_home: Path) -> None:
    for rule_id in ("personal-error", "sample-error"):
        write_user_rule(user_home=user_home, rule_id=rule_id)


@pytest.fixture
def write_hook_file() -> Callable[[Path, object], None]:

    def write(path: Path, document: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        text = document if isinstance(document, str) else json.dumps(document)
        path.write_text(text, encoding="utf-8")

    return write


@pytest.fixture
def _hide_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty = tmp_path / "no-git"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))


@pytest.fixture
def _make_ast_grep_unlaunchable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unlaunchable = tmp_path / "unlaunchable-ast-grep"
    unlaunchable.mkdir()
    for module in ("inspection", "rule_tests", "scan"):
        monkeypatch.setattr(
            f"rulepack.adapters.engine.ast_grep.{module}.locate_tool",
            lambda _name: str(unlaunchable),
        )


@pytest.fixture
def repository_with_shared_id(path_consumer: Path) -> Path:
    """The repo `_cause_ast_grep_error` breaks; the CLI tests override it."""
    write_local_check_with_pack_id(path_consumer)
    return path_consumer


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

    def write(content: str, name: str = "sample.yml") -> None:
        rules = git_repository / "lint" / "rules"
        rules.mkdir(parents=True, exist_ok=True)
        (rules / name).write_text(content, encoding="utf-8")

    return write

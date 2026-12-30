from collections import Counter
from collections.abc import Callable
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml

from rulepack.adapters.engine import (
    AstGrepPreparedScanner,
    ChecksRoot,
    read_rule_documents,
)
from rulepack.adapters.runtime import measure_phase
from rulepack.core.errors import ConfigError
from rulepack.core.models.lint import FullRootTarget, JsonScanFindings
from rulepack.core.packs import load_pack_checks
from rulepack.core.ports import PackDeps, RuleEngine
from rulepack.core.rules import open_lint_scanner
from tests.helpers.integration import (
    PROJECT_STORE,
    write_local_check_with_pack_id,
    write_source,
)


@pytest.mark.usefixtures("_ignore_rule_files")
def test_project_checks_skip_unreadable_files_when_ast_grep_ignores_them(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    loaded = rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=True)

    assert [document.id for _, document in loaded.project_checks] == ["ignored"]
    assert loaded.inspect_local(root=tmp_path, enable_all=True) == {}


@pytest.mark.usefixtures("_ignore_rule_files")
def test_project_checks_fail_when_an_ignored_document_has_no_id(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    (tmp_path / "rules" / "ignored.yml").write_text(
        "message: No id\n", encoding="utf-8"
    )

    with pytest.raises(ConfigError, match=r"ignored\.yml: every rule document needs"):
        rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=True)


def test_project_checks_name_the_yaml_error_when_a_rule_file_is_malformed(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    (tmp_path / "rules").mkdir()
    (tmp_path / "rules" / "broken.yml").write_text("id: [unclosed\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="while parsing a flow sequence"):
        rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=False)


def test_project_checks_fail_when_the_sgconfig_cannot_load(
    *, tmp_path: Path, bad_sgconfig: str, rule_engine: RuleEngine
) -> None:
    with pytest.raises(ConfigError, match=bad_sgconfig):
        rule_engine.load_project_checks(checks_dir=tmp_path, skip_unreadable=False)


def test_reading_checks_names_the_sgconfig_when_a_test_config_has_no_test_directory(
    read_sgconfig_without_test_directory: Callable[[], object],
) -> None:
    with pytest.raises(ConfigError) as error:
        read_sgconfig_without_test_directory()

    assert "sgconfig.yml: " in str(error.value)
    assert "testConfigs.0.testDir: Field required" in str(error.value)


def test_scanner_matches_the_text_when_a_rule_regex_looks_like_a_yaml_number(
    *, source_work: Path, number_like_rules: Path, rule_engine: RuleEngine
) -> None:
    source = rule_engine.discover_source_checks(root=source_work).checks
    [user_documents] = rule_engine.read_user_checks(number_like_rules)
    loaded = rule_engine.load_project_checks(
        checks_dir=source_work / "none", skip_unreadable=False
    )

    with loaded.open_scanner(
        pack_bodies=[document.body for document in source.checks.values()],
        user_groups=[[document.body for document in user_documents]],
        needs_temporary_config=True,
    ) as scanner:
        assert scanner is not None
        result = scanner.scan_json(root=source_work, target=FullRootTarget(excludes=()))

    assert isinstance(result, JsonScanFindings)
    assert sorted(finding.rule for finding in result.findings) == [
        "personal-error",
        "sample-error",
    ]


def test_scanner_reports_the_check_id_when_it_is_a_string_scalar(
    *, source_work: Path, scalar_check_id: str, rule_engine: RuleEngine
) -> None:
    source = rule_engine.discover_source_checks(root=source_work).checks
    loaded = rule_engine.load_project_checks(
        checks_dir=source_work / "none", skip_unreadable=False
    )

    with loaded.open_scanner(
        pack_bodies=[document.body for document in source.checks.values()],
        user_groups=[],
        needs_temporary_config=True,
    ) as scanner:
        assert scanner is not None
        result = scanner.scan_json(root=source_work, target=FullRootTarget(excludes=()))

    assert list(source.checks) == [scalar_check_id]
    assert isinstance(result, JsonScanFindings)
    assert {finding.rule for finding in result.findings} == {scalar_check_id}


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_engine_loads_the_project_checks_config_once_when_rules_collide(
    *, locked_consumer: Path, pack_deps: PackDeps, rule_engine: RuleEngine
) -> None:
    config = PROJECT_STORE.resolve_config(start=locked_consumer)
    checks = load_pack_checks(config=config, deps=pack_deps)

    with (
        patch.object(ChecksRoot, "load", wraps=ChecksRoot.load) as load,
        open_lint_scanner(
            config=config,
            checks=checks,
            user_rules=None,
            engine=rule_engine,
            observe_phase=measure_phase,
        ),
    ):
        pass

    loaded = [call.kwargs["checks_dir"] for call in load.call_args_list]
    assert loaded.count(config.checks_dir) == 1


@pytest.mark.usefixtures("_write_user_rules")
def test_scanner_reads_each_rule_file_once_when_packs_and_user_rules_are_set(
    *,
    path_consumer: Path,
    user_home: Path,
    pack_deps: PackDeps,
    rule_engine: RuleEngine,
) -> None:
    write_local_check_with_pack_id(path_consumer)
    project_rule = (path_consumer / "lint" / "rules" / "local.yml").resolve()
    user_rules = user_home / ".config" / "rulepack" / "lint" / "rules"
    config = PROJECT_STORE.resolve_config(start=path_consumer)
    checks = load_pack_checks(config=config, deps=pack_deps)
    read = MagicMock(wraps=read_rule_documents)

    with (
        patch("rulepack.adapters.engine.ast_grep.sgconfig.read_rule_documents", read),
        patch("rulepack.adapters.engine.ast_grep.engine.read_rule_documents", read),
        patch("rulepack.adapters.engine.ast_grep.discovery.read_rule_documents", read),
        open_lint_scanner(
            config=config,
            checks=checks,
            user_rules=user_rules,
            engine=rule_engine,
            observe_phase=measure_phase,
        ),
    ):
        reads = Counter(Path(call.args[0]).resolve() for call in read.call_args_list)

    assert reads[project_rule] == 1
    assert set(reads.values()) == {1}


def test_scanner_writes_one_sorted_rule_file_when_two_checks_are_selected(
    *,
    path_consumer: Path,
    source_work: Path,
    pack_deps: PackDeps,
    rule_engine: RuleEngine,
) -> None:
    write_source(
        root=source_work, packs={"python-core": ["sample-warning", "sample-error"]}
    )
    with (path_consumer / ".rulepack.toml").open("a", encoding="utf-8") as config_file:
        config_file.write('\n[pack_overrides.severity]\nsample-error = "info"\n')
    config = PROJECT_STORE.resolve_config(start=path_consumer)
    checks = load_pack_checks(config=config, deps=pack_deps)

    with open_lint_scanner(
        config=config,
        checks=checks,
        user_rules=None,
        engine=rule_engine,
        observe_phase=measure_phase,
    ) as (scanner, _):
        assert isinstance(scanner, AstGrepPreparedScanner)
        [rule_file] = (scanner.sgconfig.parent / "rules").iterdir()
        rules = list(yaml.safe_load_all(rule_file.read_text(encoding="utf-8")))

    assert [(rule["id"], rule["severity"]) for rule in rules] == [
        ("sample-error", "info"),
        ("sample-warning", "warning"),
    ]


def test_scanner_leaves_the_rule_folder_empty_when_no_check_is_selected(
    *, path_consumer: Path, pack_deps: PackDeps, rule_engine: RuleEngine
) -> None:
    with (path_consumer / ".rulepack.toml").open("a", encoding="utf-8") as config_file:
        config_file.write('\n[pack_overrides]\ndisable = ["sample-error"]\n')
    config = PROJECT_STORE.resolve_config(start=path_consumer)
    checks = load_pack_checks(config=config, deps=pack_deps)

    with open_lint_scanner(
        config=config,
        checks=checks,
        user_rules=None,
        engine=rule_engine,
        observe_phase=measure_phase,
    ) as (scanner, _):
        assert isinstance(scanner, AstGrepPreparedScanner)
        assert not list((scanner.sgconfig.parent / "rules").iterdir())


def test_scanner_reuses_the_repo_sgconfig_when_nothing_is_combined(
    tmp_path: Path, rule_engine: RuleEngine
) -> None:
    checks_dir = tmp_path / "lint"
    (checks_dir / "rules").mkdir(parents=True)
    sgconfig = checks_dir / "sgconfig.yml"
    sgconfig.write_text("ruleDirs: [rules]\n", encoding="utf-8")
    loaded = rule_engine.load_project_checks(
        checks_dir=checks_dir, skip_unreadable=True
    )

    with loaded.open_scanner(
        pack_bodies=[], user_groups=[], needs_temporary_config=False
    ) as scanner:
        assert scanner == AstGrepPreparedScanner(sgconfig=sgconfig)

    assert sgconfig.read_text(encoding="utf-8") == "ruleDirs: [rules]\n"


def test_scanner_removes_the_generated_files_when_the_scan_finishes(
    *, path_consumer: Path, pack_deps: PackDeps, rule_engine: RuleEngine
) -> None:
    config = PROJECT_STORE.resolve_config(start=path_consumer)
    checks = load_pack_checks(config=config, deps=pack_deps)

    with open_lint_scanner(
        config=config,
        checks=checks,
        user_rules=None,
        engine=rule_engine,
        observe_phase=measure_phase,
    ) as (scanner, _):
        assert isinstance(scanner, AstGrepPreparedScanner)
        generated = scanner.sgconfig.parent
        assert {path.name for path in generated.iterdir()} == {
            "rules",
            "sgconfig.yml",
        }

    assert not generated.exists()


def test_scanner_removes_the_generated_files_when_the_scan_fails(
    *, path_consumer: Path, pack_deps: PackDeps, rule_engine: RuleEngine
) -> None:
    config = PROJECT_STORE.resolve_config(start=path_consumer)
    checks = load_pack_checks(config=config, deps=pack_deps)
    generated: list[Path] = []

    def scan_and_fail() -> None:
        with open_lint_scanner(
            config=config,
            checks=checks,
            user_rules=None,
            engine=rule_engine,
            observe_phase=measure_phase,
        ) as (scanner, _):
            assert isinstance(scanner, AstGrepPreparedScanner)
            assert scanner.sgconfig.is_file()
            generated.append(scanner.sgconfig.parent)
            raise LookupError

    with pytest.raises(LookupError):
        scan_and_fail()

    assert len(generated) == 1
    assert not generated[0].exists()


def test_scanner_runs_a_pack_check_when_only_a_hidden_local_check_matches_its_id(
    *,
    path_consumer: Path,
    source_work: Path,
    pack_deps: PackDeps,
    rule_engine: RuleEngine,
) -> None:
    lint_directory = path_consumer / "lint"
    hidden = lint_directory / "rules" / ".hidden"
    hidden.mkdir(parents=True)
    (lint_directory / "sgconfig.yml").write_text(
        "ruleDirs: [rules]\n", encoding="utf-8"
    )
    check = source_work / "lint" / "rules" / "sample-error.yml"
    (hidden / check.name).write_bytes(check.read_bytes())
    config = PROJECT_STORE.resolve_config(start=path_consumer)

    with open_lint_scanner(
        config=config,
        checks=load_pack_checks(config=config, deps=pack_deps),
        user_rules=None,
        engine=rule_engine,
        observe_phase=measure_phase,
    ) as (scanner, _):
        assert scanner is not None
        result = scanner.scan_json(
            root=path_consumer, target=FullRootTarget(excludes=())
        )

    assert isinstance(result, JsonScanFindings)
    assert {finding.rule for finding in result.findings} == {"sample-error"}


def test_scanner_runs_pack_checks_when_the_local_sgconfig_is_empty(
    *, path_consumer: Path, pack_deps: PackDeps, rule_engine: RuleEngine
) -> None:
    (path_consumer / "lint").mkdir()
    (path_consumer / "lint" / "sgconfig.yml").touch()
    config = PROJECT_STORE.resolve_config(start=path_consumer)

    with open_lint_scanner(
        config=config,
        checks=load_pack_checks(config=config, deps=pack_deps),
        user_rules=None,
        engine=rule_engine,
        observe_phase=measure_phase,
    ) as (scanner, _):
        assert scanner is not None
        result = scanner.scan_json(
            root=path_consumer, target=FullRootTarget(excludes=())
        )

    assert isinstance(result, JsonScanFindings)
    assert {finding.rule for finding in result.findings} == {"sample-error"}


@pytest.mark.usefixtures("_write_local_check_with_pack_id")
def test_scanner_runs_the_pack_check_when_the_repo_check_is_ignored_after_caching(
    *,
    locked_consumer: Path,
    list_catalog_entries: Callable[[], list[Path]],
    pack_deps: PackDeps,
    rule_engine: RuleEngine,
) -> None:
    def scan() -> set[str]:
        config = PROJECT_STORE.resolve_config(start=locked_consumer)
        with open_lint_scanner(
            config=config,
            checks=load_pack_checks(config=config, deps=pack_deps),
            user_rules=None,
            engine=rule_engine,
            observe_phase=measure_phase,
        ) as (scanner, _):
            assert scanner is not None
            result = scanner.scan_json(
                root=locked_consumer, target=FullRootTarget(excludes=())
            )
        assert isinstance(result, JsonScanFindings)
        return {finding.rule for finding in result.findings}

    assert scan() == set()
    assert list_catalog_entries()

    (locked_consumer / "lint" / "rules" / ".ignore").write_text(
        "local.yml\n", encoding="utf-8"
    )

    assert scan() == {"sample-error"}


def test_scanner_replaces_the_cached_pack_check_when_a_shared_check_takes_its_id(
    *,
    locked_consumer: Path,
    list_catalog_entries: Callable[[], list[Path]],
    pack_deps: PackDeps,
    rule_engine: RuleEngine,
) -> None:
    (locked_consumer / "lint").mkdir()
    (locked_consumer / "lint" / "sgconfig.yml").write_text(
        "ruleDirs: [../shared]\n", encoding="utf-8"
    )
    shared = locked_consumer / "shared" / "local.yml"
    shared.parent.mkdir()
    shared.write_text(
        "id: other-check\nlanguage: Python\nseverity: error\n"
        "message: Local rule\nrule: {pattern: never_called()}\n",
        encoding="utf-8",
    )

    def scan() -> set[str]:
        config = PROJECT_STORE.resolve_config(start=locked_consumer)
        with open_lint_scanner(
            config=config,
            checks=load_pack_checks(config=config, deps=pack_deps),
            user_rules=None,
            engine=rule_engine,
            observe_phase=measure_phase,
        ) as (scanner, _):
            assert scanner is not None
            result = scanner.scan_json(
                root=locked_consumer, target=FullRootTarget(excludes=())
            )
        assert isinstance(result, JsonScanFindings)
        return {finding.rule for finding in result.findings}

    assert scan() == {"sample-error"}
    assert list_catalog_entries()

    shared.write_text(
        shared.read_text(encoding="utf-8").replace(
            "id: other-check", "id: sample-error"
        ),
        encoding="utf-8",
    )

    assert scan() == set()

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

import pytest

from .helpers import (
    list_finding_ranges,
    list_sarif_ranges,
    list_sarif_uris,
    read_sarif_results,
)


@pytest.mark.usefixtures("_write_function_rule")
def test_sarif_scan_fails_when_a_rule_fires_at_any_enabled_severity(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    completed = run_sarif_lint()

    assert completed.returncode == 1, completed.stderr
    assert "[function-definition]" in completed.stderr
    results = read_sarif_results(sarif_path)
    assert [result["ruleId"] for result in results] == ["function-definition"]
    assert list_sarif_uris(results) == ["valid/greeting.py"]
    assert results[0]["locations"][0]["physicalLocation"]["region"]["startLine"] == 6


@pytest.mark.usefixtures("_write_function_rule")
def test_sarif_ranges_match_json_details_when_a_rule_fires_at_any_enabled_severity(
    *,
    run_detailed_lint: Callable[..., tuple[int, dict[str, Any]]],
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]],
    sarif_path: Path,
) -> None:
    _, json_report = run_detailed_lint()

    completed = run_sarif_lint()

    assert completed.returncode == 1, completed.stderr
    json_ranges = list_finding_ranges(json_report["scan"]["findings"])
    assert len(json_ranges) == 1
    assert list_sarif_ranges(read_sarif_results(sarif_path)) == json_ranges


@pytest.mark.usefixtures("_stage_warning_then_clean_working_copy")
def test_sarif_ranges_match_json_details_when_scan_uses_staged_files(
    *,
    run_detailed_lint: Callable[..., tuple[int, dict[str, Any]]],
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]],
    sarif_path: Path,
) -> None:
    _, json_report = run_detailed_lint("--changed", "--staged")

    completed = run_sarif_lint("--changed", "--staged")

    assert completed.returncode == 1, completed.stderr
    json_ranges = list_finding_ranges(json_report["scan"]["findings"])
    assert len(json_ranges) == 1
    assert list_sarif_ranges(read_sarif_results(sarif_path)) == json_ranges


def test_sarif_ranges_match_json_details_when_paths_are_not_ascii(
    *,
    run_detailed_lint: Callable[..., tuple[int, dict[str, Any]]],
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]],
    sarif_path: Path,
    non_ascii_finding_locations: list[tuple[str, str, int]],
) -> None:
    _, json_report = run_detailed_lint()

    completed = run_sarif_lint()

    assert completed.returncode == 1, completed.stderr
    results = read_sarif_results(sarif_path)
    json_ranges = list_finding_ranges(json_report["scan"]["findings"])
    assert list_sarif_ranges(results) == json_ranges
    assert [location[:3] for location in json_ranges] == non_ascii_finding_locations
    assert sorted(list_sarif_uris(results)) == sorted(
        quote(file) for _, file, *_ in json_ranges
    )


def test_sarif_scan_passes_with_an_empty_report_when_code_is_clean(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    completed = run_sarif_lint()

    assert completed.returncode == 0, completed.stderr
    assert read_sarif_results(sarif_path) == []


@pytest.mark.usefixtures("_write_stale_sarif_report")
def test_sarif_report_is_empty_when_changed_selects_no_file(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    assert [result["ruleId"] for result in read_sarif_results(sarif_path)] == ["stale"]

    completed = run_sarif_lint("--changed", "--base-ref", "main")

    assert completed.returncode == 0, completed.stderr
    assert "scan skipped (no changed files to scan)" in completed.stderr
    assert read_sarif_results(sarif_path) == []


@pytest.mark.usefixtures("_stage_warning_then_clean_working_copy")
def test_sarif_reports_the_staged_content_when_scan_uses_staged_files(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    completed = run_sarif_lint("--changed", "--staged")

    assert completed.returncode == 1, completed.stderr
    assert list_sarif_uris(read_sarif_results(sarif_path)) == ["valid/staged.py"]


@pytest.mark.usefixtures("_write_broken_rule", "_write_stale_sarif_report")
def test_sarif_scan_fails_without_a_report_when_a_rule_is_broken(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], sarif_path: Path
) -> None:
    assert [result["ruleId"] for result in read_sarif_results(sarif_path)] == ["stale"]

    completed = run_sarif_lint()

    assert completed.returncode == 1
    assert "broken.yml" in completed.stderr
    assert not sarif_path.exists()


def test_sarif_is_rejected_when_combined_with_json_output(
    run_sarif_lint: Callable[..., subprocess.CompletedProcess[str]], json_flag: str
) -> None:
    completed = run_sarif_lint(json_flag)

    assert completed.returncode == 2
    assert "--sarif can't be combined with --json" in completed.stderr


def test_sarif_destination_is_rejected_when_it_would_replace_a_lint_input(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    lint_sandbox: Path,
    sample_repository: Path,
    existing_input_destination: tuple[tuple[str, ...], str],
) -> None:
    arguments, destination = existing_input_destination
    original = (sample_repository / destination).read_bytes()
    assert (lint_sandbox / destination).read_bytes() == original

    completed = run_rulepack(
        "lint", "--sarif", destination, *arguments, working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert f"SARIF destination '{Path(destination)}'" in completed.stderr
    assert (lint_sandbox / destination).read_bytes() == original


def test_sarif_destination_is_rejected_when_it_would_add_a_lint_input(
    *,
    run_rulepack: Callable[..., subprocess.CompletedProcess[str]],
    lint_sandbox: Path,
    missing_input_destination: str,
) -> None:
    assert not (lint_sandbox / missing_input_destination).exists()

    completed = run_rulepack(
        "lint", "--sarif", missing_input_destination, working_directory=lint_sandbox
    )

    assert completed.returncode == 2
    assert f"SARIF destination '{Path(missing_input_destination)}'" in completed.stderr
    assert not (lint_sandbox / missing_input_destination).exists()

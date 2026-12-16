from pathlib import Path

from rulepack.hook import (
    POST_EDIT_CHAR_BUDGET,
    STOP_CHAR_BUDGET,
    FindingsFormatter,
    ProjectScan,
)
from rulepack.hook.format import (
    MAX_ERROR_CHARS,
    MAX_MESSAGE_CHARS,
    format_project_label,
    truncate_text,
)
from rulepack.lint import StepResult

from .conftest import PrintFindingFactory
from .helpers import RETRIEVAL_COMMAND, render_findings


def test_is_silent_when_all_scans_pass() -> None:
    assert (
        FindingsFormatter(
            include_notes=True,
            char_budget=STOP_CHAR_BUDGET,
            retrieval_command=RETRIEVAL_COMMAND,
        )
        .format([ProjectScan(scan=StepResult(ok=True))])
        .lines
        == []
    )


def test_collapses_lines_when_matches_are_consecutive(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [print_finding_factory.build(line=line) for line in range(1, 11)]
    report = render_findings(findings=findings, budget=POST_EDIT_CHAR_BUDGET)
    assert report.lines == [
        "src/service.py no-print: Use logging instead of print. Lines 1-10."
    ]
    assert report.omitted == {}


def test_preserves_gaps_when_matches_are_sparse(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(line=line) for line in (1, 2, 3, 7, 10, 11, 15)
    ]
    report = render_findings(findings=findings)
    assert report.lines == [
        "src/service.py no-print: Use logging instead of print. Lines 1-3, 7, 10-11, 15."
    ]


def test_preserves_columns_when_matches_share_a_line(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(),
        print_finding_factory.build(line=2, column=7, end_column=15),
        print_finding_factory.build(line=2, column=17, end_column=25),
        print_finding_factory.build(line=3, column=1, end_line=5, end_column=2),
        print_finding_factory.build(line=6),
    ]

    lines = render_findings(findings=findings).lines

    assert lines == [
        (
            "src/service.py no-print: Use logging instead of print. "
            "Lines 1, 2:7-2:15, 2:17-2:25, 3:1-5:2, 6."
        )
    ]


def test_formats_fallbacks_when_columns_or_message_are_missing(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(
            line=1, column=4, end_line=1, end_column=None, message=""
        ),
        print_finding_factory.build(
            line=1, column=None, end_line=1, end_column=None, message=""
        ),
        print_finding_factory.build(
            line=2, column=None, end_line=4, end_column=None, message=""
        ),
        print_finding_factory.build(
            line=6,
            column=None,
            end_line=6,
            end_column=None,
            rule="other",
            message="No trailing punctuation",
        ),
    ]

    lines = render_findings(findings=findings).lines

    assert lines == [
        "src/service.py no-print: Lines 1, 1:4, 2-4.",
        "src/service.py other: No trailing punctuation. Line 6.",
    ]


def test_is_deterministic_when_input_order_varies(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    ordered = [
        print_finding_factory.build(
            file="a.py", line=1, rule="r1", severity="error", message="Err"
        ),
        print_finding_factory.build(
            file="b.py", line=3, rule="r2", severity="warning", message="Warn"
        ),
        print_finding_factory.build(
            file="b.py", line=1, rule="r2", severity="warning", message="Warn"
        ),
        print_finding_factory.build(
            file="b.py", line=1, rule="r2", severity="warning", message="Warn"
        ),
    ]
    reversed_order = list(reversed(ordered))

    first = render_findings(findings=ordered).lines
    second = render_findings(findings=reversed_order).lines

    assert (
        first
        == second
        == [
            "a.py r1: Err. Line 1.",
            "b.py r2: Warn. Lines 1, 3.",
        ]
    )


def test_orders_by_full_message_when_prefixes_match(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    prefix = "x" * MAX_MESSAGE_CHARS
    findings = [
        print_finding_factory.build(line=2, message=prefix + "b"),
        print_finding_factory.build(line=1, message=prefix + "a"),
    ]
    lines = render_findings(findings=findings).lines
    assert lines[0].endswith("Line 1.")
    assert lines[1].endswith("Line 2.")


def test_prioritizes_errors_when_severities_mix(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(
            file="a.py", line=1, rule="r-hint", severity="hint", message="H"
        ),
        print_finding_factory.build(
            file="b.py", line=1, rule="r-info", severity="info", message="I"
        ),
        print_finding_factory.build(
            file="c.py", line=1, rule="r-warn", severity="warning", message="W"
        ),
        print_finding_factory.build(
            file="d.py", line=1, rule="r-err", severity="ERROR", message="E"
        ),
        print_finding_factory.build(
            file="e.py", line=1, rule="r-none", severity=None, message="N"
        ),
    ]
    lines = render_findings(
        messages=["broken.yml failed to parse"], findings=findings
    ).lines

    assert lines == [
        "broken.yml failed to parse",
        "d.py r-err: E. Line 1.",
        "c.py r-warn: W. Line 1.",
        "b.py r-info: I. Line 1.",
        "a.py r-hint: H. Line 1.",
        "e.py r-none: N. Line 1.",
    ]


def test_separates_projects_when_file_paths_collide(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    scans = [
        ProjectScan(
            project="service-b",
            scan=StepResult(
                ok=False, findings=[print_finding_factory.build(file="app.py", line=2)]
            ),
        ),
        ProjectScan(
            project="service-a",
            scan=StepResult(
                ok=False,
                messages=["engine failed"],
                findings=[print_finding_factory.build(file="app.py", line=1)],
            ),
        ),
        ProjectScan(
            project=".",
            scan=StepResult(
                ok=False, findings=[print_finding_factory.build(file="root.py", line=3)]
            ),
        ),
    ]

    lines = (
        FindingsFormatter(
            include_notes=False,
            char_budget=STOP_CHAR_BUDGET,
            retrieval_command=RETRIEVAL_COMMAND,
        )
        .format(scans)
        .lines
    )

    assert lines == [
        "[service-a] engine failed",
        "root.py no-print: Use logging instead of print. Line 3.",
        "service-a/app.py no-print: Use logging instead of print. Line 1.",
        "service-b/app.py no-print: Use logging instead of print. Line 2.",
    ]


def test_recovery_names_each_project_root_when_a_project_is_omitted(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    scan = StepResult(ok=False, findings=[print_finding_factory.build()])
    report = FindingsFormatter(
        include_notes=False,
        char_budget=180,
        retrieval_command=RETRIEVAL_COMMAND,
    ).format([
        ProjectScan(project=name, scan=scan) for name in ("api", "web", "worker")
    ])
    assert report.lines[0].startswith("api/")
    assert report.omitted == {"web": scan.findings, "worker": scan.findings}
    assert "`rulepack lint --json-details` at each project root." in report.lines[-1]


def test_falls_back_to_scan_failed_when_empty_failure() -> None:
    lines = render_findings().lines
    assert lines == ["scan failed"]


def test_caps_text_when_messages_and_errors_are_long(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    long_message = "M" * (MAX_MESSAGE_CHARS + 50)
    long_error = "E" * (MAX_ERROR_CHARS + 50)
    lines = render_findings(
        messages=[long_error],
        findings=[print_finding_factory.build(message=long_message)],
        command="rulepack lint --changed",
    ).lines

    assert len("\n".join(lines)) <= STOP_CHAR_BUDGET
    assert lines[0].endswith("...")
    assert len(lines[0]) == MAX_ERROR_CHARS
    assert "..." in lines[1]
    assert (
        lines[-1]
        == "... details truncated. Run `rulepack lint --changed` at each project root."
    )


def test_counts_omissions_when_output_exceeds_budget(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(
            file=f"src/mod_{index}.py",
            line=1,
            rule="crit-rule",
            severity="error",
            message="Critical error in module.",
        )
        for index in range(10)
    ] + [
        print_finding_factory.build(
            file=f"src/warn_{index}.py",
            line=1,
            rule="warn-rule",
            severity="warning",
            message="Warning in module.",
        )
        for index in range(10)
    ]
    lines = render_findings(
        messages=["err-1", "err-2"],
        findings=findings,
        budget=POST_EDIT_CHAR_BUDGET,
        command="rulepack lint --personal-rules --changed",
    ).lines

    rendered = "\n".join(lines)
    assert len(rendered) <= POST_EDIT_CHAR_BUDGET
    assert lines[0] == "err-1"
    assert lines[1] == "err-2"
    assert "crit-rule" in lines[2]
    assert "omitted." in lines[-1]
    assert "`rulepack lint --personal-rules --changed`" in lines[-1]


def test_keeps_sparse_locations_when_only_message_is_capped(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(line=line, message="x" * 200, note="Fix this")
        for line in range(1, 20, 2)
    ]
    lines = render_findings(findings=findings, notes=True).lines
    assert lines[0].endswith("Lines 1, 3, 5, 7, 9, 11, 13, 15, 17, 19.")
    assert lines[1] == "no-print note: Fix this"


def test_skips_warnings_when_an_error_does_not_fit(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    lines = render_findings(
        messages=["engine failed"],
        findings=[
            print_finding_factory.build(message="x" * 160, severity="error"),
            print_finding_factory.build(message="short warning"),
        ],
        budget=220,
    ).lines
    assert lines[0] == "engine failed"
    assert "2 more findings (1 error)" in lines[1]


def test_skips_findings_when_engine_errors_are_omitted(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    lines = render_findings(
        messages=["a", "b" * 220],
        findings=[print_finding_factory.build(message="short warning")],
        budget=230,
    ).lines
    assert lines[0] == "a"
    assert "1 more error, 1 more finding" in lines[1]


def test_budgets_notes_when_remaining_space_is_limited(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(
            rule="warn-rule", severity="warning", note="Warning note " + "w" * 120
        ),
        print_finding_factory.build(
            rule="err-rule", severity="error", note="Error note " + "e" * 120
        ),
        print_finding_factory.build(rule="no-note-rule", severity="info", note=None),
    ]

    lines = render_findings(
        findings=findings, notes=True, budget=460, command="rulepack lint --changed"
    ).lines

    rendered = "\n".join(lines)
    assert len(rendered) <= 460
    assert any(line.startswith("err-rule note:") for line in lines)
    assert not any(line.startswith("warn-rule note:") for line in lines)
    assert "1 note omitted." in lines[-1]


def test_omits_notes_when_findings_are_omitted(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(
            file=f"src/file_{index}.py",
            rule=f"rule-{index}",
            severity="warning",
            note="Helpful note",
        )
        for index in range(12)
    ]

    lines = render_findings(findings=findings, notes=True, budget=300).lines

    assert len("\n".join(lines)) <= 300
    assert not any(" note: " in line for line in lines)
    assert "notes omitted." in lines[-1]


def test_counts_errors_when_only_one_fits() -> None:
    tight = render_findings(
        messages=["alpha " + "a" * 80, "beta " + "b" * 80, "gamma " + "c" * 80],
        budget=180,
    ).lines
    assert len("\n".join(tight)) <= 180
    assert tight[0].startswith("alpha ")
    assert "2 more errors omitted." in tight[-1]


def test_clips_first_error_when_budget_is_tight() -> None:
    clipped_error = render_findings(messages=["alpha " + "a" * 120], budget=115).lines
    assert len("\n".join(clipped_error)) <= 115
    assert clipped_error[0].endswith("...")


def test_clips_footer_when_no_entry_fits() -> None:
    tiny = render_findings(messages=["error" * 10], budget=30).lines
    assert len("\n".join(tiny)) <= 30
    assert tiny[0].endswith("...")


def test_hides_partial_locations_when_the_first_range_cannot_fit(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [print_finding_factory.build(line=line) for line in range(10, 110, 2)]
    report = render_findings(findings=findings, budget=153)
    assert "Lines 10" not in report.lines[0]
    assert report.omitted[""] == findings


def test_counts_hidden_locations_when_first_path_is_clipped(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(
            file="nested/" * 20 + "service.py",
            line=line,
            severity="error",
        )
        for line in (1, 5)
    ]
    report = render_findings(findings=findings, budget=110)
    assert len("\n".join(report.lines)) <= 110
    assert report.lines[0].endswith("...")
    assert "2 more findings" in report.lines[-1]
    assert report.omitted[""] == findings


def test_preserves_special_characters_when_truncated(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(
            file=f'src/dir_{index}/"quoted"\\file.py',
            line=index + 1,
            rule="quote-rule",
            severity="error",
            message='Avoid "é😀" and \\ backslashes\nand control chars.',
        )
        for index in range(12)
    ]

    lines = render_findings(
        findings=findings,
        budget=POST_EDIT_CHAR_BUDGET,
        command="rulepack lint --changed",
    ).lines
    diagnostic_text = "\n".join(lines)

    assert len(diagnostic_text) <= POST_EDIT_CHAR_BUDGET
    assert 'Avoid "\u00e9\U0001f600" and \\ backslashes and control chars.' in lines[0]
    assert "omitted." in lines[-1]


def test_lists_omitted_findings_when_locations_are_trimmed(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(line=line * 2, severity="error")
        for line in range(1, 50)
    ]

    report = FindingsFormatter(
        include_notes=False,
        char_budget=200,
        retrieval_command=RETRIEVAL_COMMAND,
    ).format([ProjectScan(project="api", scan=StepResult(ok=False, findings=findings))])

    assert len("\n".join(report.lines)) <= 200
    assert "(+" in report.lines[0]
    shown = {
        int(token)
        for token in report.lines[0].split("Lines ")[1].split(" (")[0].split(", ")
    }
    omitted = report.omitted["api"]
    assert omitted
    assert {finding.line for finding in omitted} == {f.line for f in findings} - shown
    assert (
        f"{len(omitted)} more findings ({len(omitted)} errors) omitted."
        in report.lines[-1]
    )


def test_truncate_text_fills_with_dots_when_limit_leaves_no_room() -> None:
    assert truncate_text("abcdef", limit=3) == "..."
    assert truncate_text("abcdef", limit=2) == ".."


def test_format_project_label_is_relative_when_root_is_inside_workspace(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "repo"
    subproject = workspace / "packages" / "api"
    outside = tmp_path / "other"

    assert format_project_label(root=workspace, workspace=workspace) == "."
    assert format_project_label(root=subproject, workspace=workspace) == "packages/api"
    assert format_project_label(root=outside, workspace=workspace) == outside.as_posix()

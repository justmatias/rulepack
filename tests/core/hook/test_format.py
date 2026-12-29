from rulepack.core.hook.format import (
    MAX_ERROR_CHARS,
    MAX_MESSAGE_CHARS,
    POST_EDIT_CHAR_BUDGET,
    STOP_CHAR_BUDGET,
    FindingsFormatter,
)
from rulepack.core.models.hook import ProjectScan
from rulepack.core.models.lint import (
    StepFailedError,
    StepFailedFindings,
    StepFailedReport,
    list_findings,
)

from .conftest import PrintFindingFactory
from .helpers import RETRIEVAL_COMMAND, render_findings


def test_prints_the_message_once_when_a_rule_repeats(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [print_finding_factory.build(line=line) for line in (1, 2, 7)]
    report = render_findings(findings=findings, budget=POST_EDIT_CHAR_BUDGET)
    assert report.lines == [
        "src/service.py:1 no-print: Use logging instead of print.",
        "src/service.py:2 no-print",
        "src/service.py:7 no-print",
    ]
    assert report.omitted == {}


def test_prints_each_message_when_a_rule_has_distinct_messages(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(line=1, message="Replace print(a)."),
        print_finding_factory.build(line=2, message="Replace print(b)."),
        print_finding_factory.build(line=3, message="Replace print(a)."),
    ]

    assert render_findings(findings=findings).lines == [
        "src/service.py:1 no-print: Replace print(a).",
        "src/service.py:2 no-print: Replace print(b).",
        "src/service.py:3 no-print",
    ]


def test_keeps_every_line_when_the_report_exactly_fits(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [print_finding_factory.build(line=line) for line in (1, 2)]
    lines = [
        "src/service.py:1 no-print: Use logging instead of print.",
        "src/service.py:2 no-print",
    ]

    report = render_findings(findings=findings, budget=len("\n".join(lines)))

    assert report.lines == lines
    assert report.omitted == {}


def test_keeps_a_line_when_it_exactly_fits_beside_the_omission_footer(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [print_finding_factory.build(line=line) for line in (1, 2)]
    findings.append(print_finding_factory.build(line=3, message="x" * 100))
    lines = [
        "src/service.py:1 no-print: Use logging instead of print.",
        "src/service.py:2 no-print",
        "... 1 more omitted. Run `rulepack lint --json` at each project root.",
    ]

    report = render_findings(findings=findings, budget=len("\n".join(lines)))

    assert report.lines == lines
    assert report.omitted == {"": findings[2:]}


def test_stays_within_budget_when_many_engine_errors_are_long() -> None:
    messages = [f"rule-{index} " + "E" * MAX_ERROR_CHARS for index in range(20)]

    report = render_findings(messages=messages, budget=POST_EDIT_CHAR_BUDGET)

    assert len("\n".join(report.lines)) <= POST_EDIT_CHAR_BUDGET
    assert "18 more omitted." in report.lines[-1]
    assert report.omitted == {}


def test_omits_the_message_when_a_finding_has_none(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    lines = render_findings(findings=[print_finding_factory.build(message="")]).lines

    assert lines == ["src/service.py:1 no-print"]


def test_orders_by_path_then_line_when_input_order_varies(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    ordered = [
        print_finding_factory.build(file="a.py", line=9),
        print_finding_factory.build(file="b.py", line=1, column=1),
        print_finding_factory.build(file="b.py", line=1, column=9),
        print_finding_factory.build(file="b.py", line=3),
    ]

    first = render_findings(findings=ordered).lines
    second = render_findings(findings=list(reversed(ordered))).lines

    assert first == second
    assert [line.split(" ")[0] for line in first] == [
        "a.py:9",
        "b.py:1",
        "b.py:1",
        "b.py:3",
    ]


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
            file="d.py", line=1, rule="r-err", severity="error", message="E"
        ),
    ]
    lines = render_findings(
        messages=["broken.yml failed to parse"], findings=findings
    ).lines

    assert lines == [
        "broken.yml failed to parse",
        "d.py:1 r-err: E",
        "c.py:1 r-warn: W",
        "b.py:1 r-info: I",
        "a.py:1 r-hint: H",
    ]


def test_separates_projects_when_file_paths_collide(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    scans = [
        ProjectScan(
            project="service-b",
            scan=StepFailedFindings(
                findings=[print_finding_factory.build(file="app.py", line=2)]
            ),
        ),
        ProjectScan(
            project="service-a",
            scan=StepFailedFindings(
                findings=[print_finding_factory.build(file="app.py", line=1)]
            ),
        ),
        ProjectScan(
            project="service-c",
            scan=StepFailedError(messages=["engine failed"]),
        ),
        ProjectScan(
            project=".",
            scan=StepFailedFindings(
                findings=[print_finding_factory.build(file="root.py", line=3)]
            ),
        ),
    ]

    lines = (
        FindingsFormatter(
            char_budget=STOP_CHAR_BUDGET,
            retrieval_command=RETRIEVAL_COMMAND,
        )
        .format(scans)
        .lines
    )

    assert lines == [
        "[service-c] engine failed",
        "root.py:3 no-print: Use logging instead of print.",
        "service-a/app.py:1 no-print",
        "service-b/app.py:2 no-print",
    ]


def test_omits_root_prefix_from_errors_when_projects_mix() -> None:
    scans = [
        ProjectScan(
            project=".",
            scan=StepFailedError(messages=["root engine failed"]),
        ),
        ProjectScan(
            project="service",
            scan=StepFailedError(messages=["service engine failed"]),
        ),
    ]

    lines = (
        FindingsFormatter(
            char_budget=STOP_CHAR_BUDGET,
            retrieval_command=RETRIEVAL_COMMAND,
        )
        .format(scans)
        .lines
    )

    assert lines == ["root engine failed", "[service] service engine failed"]


def test_recovery_names_each_project_root_when_a_project_is_omitted(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    scans = [
        ProjectScan(
            project=name,
            scan=StepFailedFindings(
                findings=[print_finding_factory.build(message=f"Use {name} logging.")]
            ),
        )
        for name in ("api", "web", "worker")
    ]
    report = FindingsFormatter(
        char_budget=130,
        retrieval_command=RETRIEVAL_COMMAND,
    ).format(scans)
    assert report.lines[0].startswith("api/")
    assert report.omitted == {
        "web": list_findings(scans[1].scan),
        "worker": list_findings(scans[2].scan),
    }
    assert "`rulepack lint --json` at each project root." in report.lines[-1]


def test_falls_back_to_scan_failed_when_empty_failure() -> None:
    lines = (
        FindingsFormatter(
            char_budget=STOP_CHAR_BUDGET,
            retrieval_command=RETRIEVAL_COMMAND,
        )
        .format([ProjectScan(scan=StepFailedReport())])
        .lines
    )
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
        for index in range(20)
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


def test_stops_at_the_first_line_that_does_not_fit_when_over_budget(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [
        print_finding_factory.build(line=1, severity="error"),
        print_finding_factory.build(line=2, severity="error", message="x" * 160),
        print_finding_factory.build(line=3, message="short"),
    ]
    report = render_findings(findings=findings, budget=200)

    assert report.lines == [
        "src/service.py:1 no-print: Use logging instead of print.",
        "... 2 more omitted. Run `rulepack lint --json` at each project root.",
    ]
    assert report.omitted == {"": findings[1:]}


def test_omits_every_finding_when_an_engine_error_does_not_fit(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [print_finding_factory.build(message="short")]
    report = render_findings(messages=["a", "b" * 220], findings=findings, budget=230)

    assert report.lines[0] == "a"
    assert "2 more omitted." in report.lines[-1]
    assert report.omitted == {"": findings}


def test_prints_only_the_footer_when_the_first_line_exceeds_the_budget(
    print_finding_factory: type[PrintFindingFactory],
) -> None:
    findings = [print_finding_factory.build(file="nested/" * 30 + "service.py")]
    report = render_findings(findings=findings, budget=150)

    assert report.lines == [
        "... 1 more omitted. Run `rulepack lint --json` at each project root."
    ]
    assert report.omitted == {"": findings}


def test_report_stays_within_budget_when_lines_are_omitted(
    print_finding_factory: type[PrintFindingFactory], tight_budget: int
) -> None:
    findings = [
        print_finding_factory.build(line=line, message="m" * 200)
        for line in range(1, 4)
    ]
    lines = render_findings(messages=["engine failed"], findings=findings).lines
    bounded = render_findings(
        messages=["engine failed"], findings=findings, budget=tight_budget
    ).lines

    assert lines[-1].startswith("... details truncated.")
    assert len("\n".join(bounded)) <= tight_budget

import ael
import ael.impl
import ael.ref

# What users and consumer repositories depend on.

ael.Interface("cli_commands") {
    title = "Commands and exit codes"
    statement = "Scripts and CI depend on the command names, flags and exit codes of rulepack."
    description = "website/src/content/docs/reference.md lists them. Lint exits 1 when the scan fails and 2 for a usage, config, lock, git, filesystem or process-launch error. The bound test guards only exit 2 for a pack error."
    mechanism = "api"
    compatibility = "While on 0.x, a breaking change needs ! in the pull request title and bumps the minor version."
}

ael.Interface("lint_json") {
    title = "The lint JSON report"
    statement = "CI jobs and agents parse the scan object that rulepack lint --json prints."
    mechanism = "format"
    compatibility = "Keys consumers read stay: scan.ok, scan.skipped and scan.findings."
}

ael.Interface("agent_hook_protocol") {
    title = "Agent hook payloads"
    statement = "Each coding agent sends its own hook payload and reads the response shape it expects."
    description = "Claude Code and Codex read stderr with exit 2. Cursor and Antigravity read JSON on stdout with exit 0."
    mechanism = "wire"
}

ael.Interface("project_files") {
    title = "Committed project files"
    statement = "Consumer repositories commit .rulepack.toml and rulepack.lock, so later releases must still read them."
    mechanism = "format"
    compatibility = "An unknown config key is an error, so removing a key breaks the repositories that set it."
}

ael.Interface("pack_manifest") {
    title = "The pack source manifest"
    statement = "Pack authors publish packs through packs.toml and the lint folder at the source root."
    description = "No bound test pins the format that published sources rely on."
    mechanism = "format"
}

impl.Bind(ref.interface("cli_commands")) {
    code = [impl.symbol("report_results")]
    verified_by = [impl.symbol("test_lint_exits_with_code_2_and_no_traceback_when_a_pack_error_occurs", purpose = "Removes the manifest and asserts lint exits 2 with the reason and no traceback.")]
}

impl.Bind(ref.interface("lint_json")) {
    code = [impl.symbol("report_results"), impl.symbol("StepResult")]
    verified_by = [
        impl.symbol("test_json_includes_the_range_and_note_when_the_scan_finds_a_match", purpose = "Asserts every field of a finding in the JSON report."),
        impl.symbol("test_json_scan_reports_diagnostic_when_engine_output_is_unusable", purpose = "Asserts the scan object's ok, skipped and findings keys."),
    ]
}

impl.Bind(ref.interface("agent_hook_protocol")) {
    code = [impl.symbol("Harness::write"), impl.symbol("Cursor::write"), impl.symbol("Antigravity::write")]
    verified_by = [
        impl.symbol("test_post_edit_reports_all_findings_when_codex_applies_a_patch", purpose = "Sends a Codex patch and reads the findings on stderr with exit 2."),
        impl.symbol("test_stop_returns_followup_when_cursor_event_name_is_absent", purpose = "Sends a Cursor payload and reads the followup response."),
        impl.symbol("test_preserves_result_when_edit_has_findings", purpose = "Sends an Antigravity edit and asserts the original result survives next to the findings."),
    ]
}

impl.Bind(ref.interface("project_files")) {
    code = [impl.symbol("ProjectConfig"), impl.symbol("render_lock")]
    verified_by = [
        impl.symbol("test_lock_keeps_its_committed_format_when_names_need_quoting", purpose = "Compares the written lock byte for byte."),
        impl.symbol("test_config_fails_when_key_is_unknown", purpose = "Loads a config with an unknown key and asserts the error."),
    ]
}

impl.Bind(ref.interface("pack_manifest")) {
    code = [impl.symbol("Manifest")]
}

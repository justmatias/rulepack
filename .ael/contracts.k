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

ael.Requirement("report_new_findings_to_agents") {
    title = "Agents see new findings"
    statement = "A coding agent sees the findings its own edits introduced, while it can still fix them."
}

ael.Requirement("upgrade_on_request") {
    title = "Upgrades only on request"
    statement = "A repository moves to newer rules only when someone runs a command that moves the pin."
}

ael.Requirement("validate_packs_before_publishing") {
    title = "Pack authors validate sources"
    statement = "A pack author can check a source for missing checks, examples and failing rule tests before publishing."
}

ael.Constraint("supported_python") {
    title = "Supported Python versions"
    statement = "The package runs on Python 3.12 or newer."
    category = "platform"
    scope = [ref.component("cli")]
}

ael.Constraint("capped_ast_grep") {
    title = "Capped ast-grep range"
    statement = "Each new ast-grep minor release is adopted only after the tests pass on it."
    category = "compatibility"
    scope = [ref.component("engine")]
}

ael.Assumption("ast_grep_trace_keeps_its_keys") {
    title = "The trace keeps its keys"
    statement = "Patch releases of ast-grep keep the keys of the inspect trace that the engine reads."
    if_broken = "A targeted scan silently keeps every requested file, or a command that reads rule severities fails with a config error."
}

# What happens, in what order.

ael.State(ref.component("packs"), "lock_file") {
    title = "The lock file"
    statement = "rulepack.lock records the git URL, ref and commit of each git source."
    form = "store"
    persistence = "disk"
    preserves = [ref.invariant("locked_commit_supplies_packs")]
}

ael.State(ref.component("hook"), "session_history") {
    title = "Reported findings per session"
    statement = "The user's cache folder records which findings each agent session has already seen."
    form = "store"
    persistence = "disk"
    preserves = [ref.invariant("each_finding_reported_once")]
}

ael.Operation(ref.component("packs"), "lock_project_sources") {
    title = "Lock sources"
    statement = "Pins each git source, keeps pins that still match, and writes the lock only after every selected pack builds."
    reads = [ref.component("packs").state("lock_file")]
    writes = [ref.component("packs").state("lock_file")]
    satisfies = [ref.requirement("upgrade_on_request")]
    preserves = [ref.invariant("locked_commit_supplies_packs")]
    errors = {unbuildable = "A selected pack cannot build. The lock is left as it was."}
}

ael.Operation(ref.component("packs"), "upgrade_sources") {
    title = "Upgrade sources"
    statement = "Moves git sources to newer pins, writing the config before the lock."
    reads = [ref.component("packs").state("lock_file")]
    writes = [ref.component("packs").state("lock_file")]
    satisfies = [ref.requirement("upgrade_on_request")]
    preserves = [ref.invariant("interrupted_upgrade_recovers")]
    post = ["With dry_run, neither file is written."]
    errors = {unbuildable = "A new pin cannot build a selected pack. Neither file is written."}
}

ael.Operation(ref.component("hook"), "report") {
    title = "Report findings"
    statement = "Formats the scans of one run and records only the findings that fitted in the report."
    reads = [ref.component("hook").state("session_history")]
    writes = [ref.component("hook").state("session_history")]
    satisfies = [ref.requirement("report_new_findings_to_agents")]
    preserves = [ref.invariant("each_finding_reported_once")]
    description = "Takes the session lock before it reads any history."
}

ael.Invariant("each_finding_reported_once") {
    title = "Each finding reported once"
    statement = "A session with an ID sees each finding once while its history is kept, and a finding left out of a bounded report comes back later."
    category = "consistency"
    scope = [ref.component("hook")]
}

ael.Invariant("hook_failure_does_not_block") {
    title = "A failing hook lets work continue"
    statement = "A hook that cannot finish its scan warns and exits 0 when it has nothing to report."
    category = "safety"
    scope = [ref.component("hook")]
}

ael.Invariant("interrupted_upgrade_recovers") {
    title = "An interrupted upgrade recovers"
    statement = "Rerunning an upgrade that stopped between the two writes reports every change and finishes them."
    category = "consistency"
    scope = [ref.component("packs")]
}

ael.Decision("upgrade_writes_config_first") {
    title = "Write the config first"
    statement = "An upgrade writes .rulepack.toml before rulepack.lock."
    rationale = "After a crash, a rerun still sees the old lock and reports every change."
    governs = [ref.component("packs").operation("upgrade_sources")]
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
impl.Bind(ref.component("packs").operation("lock_project_sources")) {
    code = [impl.symbol("lock_project_sources")]
    verified_by = [impl.symbol("test_lock_preserves_files_when_a_new_source_duplicates_a_check", purpose = "Locks a selection that cannot load and asserts the files are unchanged.")]
}
impl.Bind(ref.component("packs").operation("upgrade_sources")) {
    code = [impl.symbol("upgrade_sources")]
    verified_by = [impl.symbol("test_upgrade_prints_commit_changes_and_writes_nothing_when_dry_run", purpose = "Asserts a dry run lists the change and leaves both files.")]
}
impl.Bind(ref.component("hook").operation("report")) {
    code = [impl.symbol("FindingsReporter::report")]
}
impl.Bind(ref.invariant("each_finding_reported_once")) {
    verified_by = [
        impl.symbol("test_stop_is_silent_when_session_already_reported_findings", purpose = "Runs stop twice in one session and asserts the second is quiet."),
        impl.symbol("test_stop_reports_omitted_and_new_findings_when_previous_report_was_bounded", purpose = "Overflows one report and asserts the next shows what was left out."),
    ]
}
impl.Bind(ref.invariant("hook_failure_does_not_block")) {
    verified_by = [
        impl.symbol("test_post_edit_warns_when_time_budget_expires", purpose = "Expires the budget and asserts exit 0 with a warning."),
        impl.symbol("test_post_edit_warns_when_lint_cannot_run", purpose = "Selects a missing source and asserts exit 0 with the reason."),
    ]
}
impl.Bind(ref.invariant("interrupted_upgrade_recovers")) {
    unverified = [impl.Gap { reason = "No test interrupts an upgrade between the two writes. The one from #567 was removed in #608." }]
}

import ael
import ael.impl
import ael.ref

ael.Decision("fixed_hook_budget") {
    title = "Fixed hook time budget"
    statement = "Agent hooks stop on their own after a fixed budget that sits below the supported agents' default timeouts."
    rationale = "The hook can report partial results before the agent kills it (#543)."
    governs = [ref.component("hook")]
    rejected_alternatives = {configurable_timeout = "The agent already has a timeout setting, so a second one adds a way to misconfigure the pair."}
}

ael.Decision("hook_state_in_user_cache") {
    title = "Hook state in the user cache"
    statement = "The hook lock and session histories live in the user's cache folder, never in the shared temp directory."
    rationale = "In a shared directory one account's lock blocks another's (#575)."
    governs = [ref.component("hook")]
    rejected_alternatives = {per_user_temp_folder = "A folder under /tmp would need ownership and symlink checks."}
}

ael.Decision("agent_facts_in_one_place") {
    title = "Declare each agent once"
    statement = "Each agent's hook files, events, edit tools and matcher are declared in one place that hook doctor also reads."
    rationale = "Adding an agent meant editing three places, and adapter names could drift from the ones hook doctor checks (#690)."
    governs = [ref.component("hook")]
}

ael.Decision("one_hook_deadline") {
    title = "One hook deadline"
    statement = "A hook scan runs inside apply_deadline, which caps every Git and ast-grep call, and the session lock waits only for the time left."
    rationale = "A collector outside that block carried its own deadline and repeated the remaining-time arithmetic (#685)."
    governs = [ref.component("hook"), ref.component("utils")]
}

ael.Requirement("report_new_findings_to_agents") {
    title = "Agents see new findings"
    statement = "A coding agent sees the findings its own edits introduced, while it can still fix them."
}

ael.State(ref.component("hook"), "session_history") {
    title = "Reported findings per session"
    statement = "The user's cache folder records which findings each agent session has already seen."
    form = "store"
    persistence = "disk"
    preserves = [ref.invariant("each_finding_reported_once")]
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

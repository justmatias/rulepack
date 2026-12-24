import ael
import ael.impl
import ael.ref

ael.Invariant("scan_modes_agree") {
    title = "Scan modes agree"
    statement = "Full, explicit-file and changed-file scans report the same paths for the same files."
    category = "consistency"
    scope = [ref.component("lint")]
}

impl.Bind(ref.invariant("scan_modes_agree")) {
    verified_by = [impl.symbol("test_scan_reports_the_same_paths_when_only_the_mode_changes", purpose = "Runs each scan mode on the same files and compares the reported paths.")]
    unverified = [impl.Gap { reason = "Exclusion patterns, severity overrides and hooks are not compared across modes (#398)." }]
}

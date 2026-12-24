import ael
import ael.impl
import ael.ref

ael.Invariant("locked_commit_supplies_packs") {
    title = "The locked commit supplies packs"
    statement = "Loading a git source uses the commit in rulepack.lock, including when the cache is cold."
    category = "consistency"
    scope = [ref.component("packs")]
}

ael.Invariant("source_git_leaves_caller_repository") {
    title = "Source Git spares the caller's repository"
    statement = "Fetching a pack source never changes the refs or config of the repository that rulepack runs in."
    category = "safety"
    scope = [ref.component("packs")]
}

ael.Decision("build_packs_in_one_place") {
    title = "Build packs in one place"
    statement = "SourceCatalog.build_packs is the only caller of build_pack."
    rationale = "A second build loop drifted from the first and skipped checks that lint enforces (#247)."
    governs = [ref.component("packs").operation("build_packs")]
    rejected_alternatives = {per_command_loop = "Each command's own loop accepted selections that lint then refused (#247)."}
}

ael.Operation(ref.component("packs"), "build_packs") {
    title = "Build packs"
    statement = "Builds each referenced pack and collects one error per pack that cannot build."
    preserves = [ref.invariant("packs_build_through_one_path")]
}

ael.Decision("source_git_ignores_repository_variables") {
    title = "Source Git ignores repository variables"
    statement = "Git commands for a pack source run without the variables that point Git at the caller's repository."
    rationale = "Git exports GIT_DIR to hooks in linked worktrees, and a source fetch then pruned the user's local branches (#676)."
    governs = [ref.component("packs"), ref.invariant("source_git_leaves_caller_repository")]
    rejected_alternatives = {strip_every_git_variable = "GIT_CONFIG_COUNT and GIT_CONFIG_PARAMETERS can hold the credentials for a source."}
}

ael.Decision("pin_sources_in_one_place") {
    title = "Create source pins in one place"
    statement = "Every lock entry is created by pin_source."
    rationale = "A change to what a lock entry records had to be made in three places (#713)."
    governs = [ref.component("packs")]
}

ael.Requirement("upgrade_on_request") {
    title = "Upgrades only on request"
    statement = "A repository moves to newer rules only when someone runs a command that moves the pin."
}

ael.State(ref.component("packs"), "lock_file") {
    title = "The lock file"
    statement = "rulepack.lock records the git URL, ref and commit of each git source."
    form = "store"
    persistence = "disk"
    preserves = [ref.invariant("locked_commit_supplies_packs")]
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

impl.Bind(ref.component("packs").operation("build_packs")) {
    code = [impl.symbol("SourceCatalog::build_packs")]
}

impl.Bind(ref.invariant("locked_commit_supplies_packs")) {
    verified_by = [
        impl.symbol("test_lint_fetches_the_locked_commits_when_the_cache_is_cold", purpose = "Evicts the cache and asserts lint still reads the locked packs."),
        impl.symbol("test_list_fetches_the_locked_commit_when_no_ref_points_at_it", purpose = "Rewrites the source history, evicts the cache and asserts list reports the locked commit."),
    ]
}

impl.Bind(ref.invariant("source_git_leaves_caller_repository")) {
    verified_by = [impl.symbol("test_fetch_clone_leaves_the_hook_repository_alone_when_git_dir_is_set", purpose = "Sets GIT_DIR to a repository with a local-only branch, fetches twice and compares its refs and config.")]
}

impl.Bind(ref.component("packs").operation("lock_project_sources")) {
    code = [impl.symbol("lock_project_sources")]
    verified_by = [impl.symbol("test_lock_preserves_files_when_a_new_source_duplicates_a_check", purpose = "Locks a selection that cannot load and asserts the files are unchanged.")]
}

impl.Bind(ref.component("packs").operation("upgrade_sources")) {
    code = [impl.symbol("upgrade_sources")]
    verified_by = [impl.symbol("test_upgrade_prints_commit_changes_and_writes_nothing_when_dry_run", purpose = "Asserts a dry run lists the change and leaves both files.")]
}

impl.Bind(ref.invariant("interrupted_upgrade_recovers")) {
    unverified = [impl.Gap { reason = "No test interrupts an upgrade between the two writes. The one from #567 was removed in #608." }]
}

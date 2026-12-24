import ael
import ael.ref

ael.Decision("one_way_per_setting") {
    title = "One way per setting"
    statement = "Each setting has exactly one place, and a removed setting is an error that is never migrated."
    rationale = "Every alternative configuration path has to be documented, tested and kept consistent (#535 to #545)."
    governs = [ref.component("config"), ref.component("cli")]
}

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

ael.Decision("ast_grep_yaml_through_sgconfig") {
    title = "Read ast-grep YAML in sgconfig"
    statement = "Every package reads ast-grep YAML through rulepack.sgconfig, which follows YAML 1.2 like ast-grep."
    rationale = "PyYAML's default YAML 1.1 loader turned an unquoted on into a boolean and crashed lint (#156)."
    governs = [ref.component(name) for name in ["sgconfig", "packs", "rules", "verify"]]
}

ael.Decision("trust_the_ast_grep_trace") {
    title = "Trust the ast-grep trace"
    statement = "The engine parses ast-grep's documented inspect trace by key, and the dependency cap holds back untested minor releases."
    rationale = "ast-grep declined a structured trace (ast-grep#3199), so tests against each new minor version catch format changes."
    governs = [ref.component("engine")]
    rejected_alternatives = {format_guards = "Unrecognized-output checks duplicate what the version cap and the real ast-grep tests cover (#558)."}
}

ael.Decision("commands_load_on_demand") {
    title = "Commands load on demand"
    statement = "The CLI imports only the command being run."
    rationale = "Importing every command made even --version pay for all features (#611)."
    governs = [ref.component("cli")]
}

ael.Decision("source_git_ignores_repository_variables") {
    title = "Source Git ignores repository variables"
    statement = "Git commands for a pack source run without the variables that point Git at the caller's repository."
    rationale = "Git exports GIT_DIR to hooks in linked worktrees, and a source fetch then pruned the user's local branches (#676)."
    governs = [ref.component("packs"), ref.invariant("source_git_leaves_caller_repository")]
    rejected_alternatives = {strip_every_git_variable = "GIT_CONFIG_COUNT and GIT_CONFIG_PARAMETERS can hold the credentials for a source."}
}

ael.Decision("settings_without_pydantic_settings") {
    title = "Settings without pydantic-settings"
    statement = "rulepack.utils.settings reads the environment into a Pydantic BaseModel."
    rationale = "Importing pydantic-settings for two variables was the largest startup cost of every command and agent hook (#638)."
    governs = [ref.component("utils")]
    rejected_alternatives = {pydantic_settings = "Every command and hook paid for its import."}
}

ael.Decision("strict_internal_models") {
    title = "Strict models inside rulepack"
    statement = "Models of rulepack's own values and files reject unknown fields, while models of the environment, agent payloads, hook files, ast-grep files and output, and saved session state tolerate them."
    rationale = "A misspelled argument was silently ignored in packages that could not import rulepack.config (#711)."
    governs = [ref.component(name) for name in ["utils", "engine", "hook"]]
}

ael.Decision("pin_sources_in_one_place") {
    title = "Create source pins in one place"
    statement = "Every lock entry is created by pin_source."
    rationale = "A change to what a lock entry records had to be made in three places (#713)."
    governs = [ref.component("packs")]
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

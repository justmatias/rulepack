import ael
import ael.ref

ael.Decision("trust_the_ast_grep_trace") {
    title = "Trust the ast-grep trace"
    statement = "The engine parses ast-grep's documented inspect trace by key, and the dependency cap holds back untested minor releases."
    rationale = "ast-grep declined a structured trace (ast-grep#3199), so tests against each new minor version catch format changes."
    governs = [ref.component("engine")]
    rejected_alternatives = {format_guards = "Unrecognized-output checks duplicate what the version cap and the real ast-grep tests cover (#558)."}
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

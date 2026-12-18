import ael
import ael.impl
import ael.ref

ael.Component("consumer") {
    title = "Pack loading"
    statement = "Build the selected references from a locked source."
    preserves = [ref.invariant("shared_validation")]
}
ael.Component("validation") {
    title = "Source validation"
    statement = "Validate all listed checks before publishing a source."
    preserves = [ref.invariant("shared_validation")]
}
ael.Component("application") {
    title = "Command infrastructure"
    statement = "Resolve inputs and report command results."
}
ael.Invariant("shared_validation") {
    title = "Use the same build path for consumers and publishers"
    category = "safety"
    statement = "Call catalog.build_packs for every selection. Never loop over build_pack. Reject invalid selections without writing config or lock."
    scope = [ref.component("consumer"), ref.component("validation")]
}
ael.Decision("single_builder") {
    title = "Centralize pack validation"
    statement = "Use the catalog batch builder even for a single reference."
    rationale = "A second selection path skipped checks in #247 and required #252."
    governs = [ref.invariant("shared_validation")]
    rejected_alternatives = {direct_loop = "Duplicates error handling and wildcard expansion."}
}
ael.Operation(ref.component("consumer"), "load") {
    title = "Load locked packs"
    statement = "Resolve references against the supplied lock snapshot."
    preserves = [ref.invariant("shared_validation")]
}
impl.Bind(ref.component("consumer")) { owns = [impl.glob("rulepack/packs/**")] }
impl.Bind(ref.component("validation")) { owns = [impl.glob("rulepack/verify/**")] }
impl.Bind(ref.component("application")) {
    owns = [impl.glob("rulepack/*.py"), impl.glob("scripts/**")] + [impl.glob("rulepack/" + name + "/**") for name in ["cli","config","engine","hook","lint","rules","utils"]]
}
impl.Bind(ref.component("consumer").operation("load")) {
    code = [impl.symbol("load_packs", file="rulepack/packs/loading.py")]
}
impl.Bind(ref.invariant("shared_validation")) {
    verified_by = [
        impl.symbol("test_add_preserves_files_when_the_source_cannot_build_the_pack"),
        impl.symbol("test_source_lint_fails_naming_the_check_when_a_listed_check_has_no_file"),
    ]
}

import ael
import ael.impl
import ael.ref

ael.Component("cli") {
    title = "CLI"
    statement = "Parses the command line and dispatches to one feature."
}

ael.Component("config") {
    title = "Config"
    statement = "Resolves project settings without importing a feature or the engine."
    forbids = [
        ael.Forbid(ref.component(target)) { per = [ref.decision("dependencies_point_one_way")] }
        for target in ["cli", "engine", "hook", "init", "lint", "packs", "rules", "scripts", "verify"]
    ]
}

ael.Component("engine") {
    title = "Engine"
    statement = "Runs ast-grep and turns its output into findings."
    forbids = [
        ael.Forbid(ref.component(target)) { per = [ref.decision("dependencies_point_one_way")] }
        for target in ["cli", "config", "errors", "hook", "init", "lint", "packs", "rules", "scripts", "sgconfig", "verify"]
    ]
}

ael.Component("errors") {
    title = "Errors"
    statement = "Exception types a command can report without a traceback."
}

ael.Component("hook") {
    title = "Hook"
    statement = "Checks files an agent edited and reports the findings back to that agent."
}

ael.Component("init") {
    title = "Init"
    statement = "Plans and writes a starter project, then stops before lint."
}

ael.Component("lint") {
    title = "Lint"
    statement = "Selects files and judges the ast-grep scan of those files."
}

ael.Component("packs") {
    title = "Packs"
    statement = "Fetches, selects and builds the rule packs a project pins."
    preserves = [ref.invariant("packs_built_in_one_place")]
}

ael.Component("rules") {
    title = "Rules"
    statement = "Combines pack, project and personal checks into one ast-grep configuration."
}

ael.Component("scripts") {
    title = "Maintainer scripts"
    statement = "Profiles lint latency for CI and is not part of the installed package."
}

ael.Component("sgconfig") {
    title = "ast-grep files"
    statement = "Reads ast-grep rule files for every feature that needs them."
    forbids = [
        ael.Forbid(ref.component(target)) { per = [ref.decision("dependencies_point_one_way")] }
        for target in ["cli", "engine", "hook", "init", "lint", "packs", "rules", "scripts", "verify"]
    ]
}

ael.Component("utils") {
    title = "Utilities"
    statement = "Leaf helpers shared by the rest of the package."
    forbids = [
        ael.Forbid(ref.component(target)) { per = [ref.decision("dependencies_point_one_way")] }
        for target in ["cli", "config", "engine", "errors", "hook", "init", "lint", "packs", "rules", "scripts", "sgconfig", "verify"]
    ]
}

ael.Component("verify") {
    title = "Pack validation"
    statement = "Checks a pack source with the same build the loader uses."
    preserves = [ref.invariant("packs_built_in_one_place")]
}

ael.Operation(ref.component("packs"), "build_packs") {
    title = "Build packs"
    statement = "Builds each selected pack and reports every pack that cannot build."
    preserves = [ref.invariant("packs_built_in_one_place")]
}

ael.Invariant("packs_built_in_one_place") {
    category = "safety"
    title = "Packs are built in one place"
    statement = "Pack selection and source validation build through packs::build_packs, so both refuse a pack that cannot build with the same error and leave the config and lock unwritten."
    scope = [ref.component("packs"), ref.component("verify")]
}

ael.Decision("dependencies_point_one_way") {
    title = "Dependencies point one way"
    statement = "Features may depend on config, sgconfig and the engine. Those packages do not depend back on a feature or the CLI."
    rationale = "The engine and the settings parser stay usable without the commands that call them."
    governs = [ref.component("utils"), ref.component("engine"), ref.component("config"), ref.component("sgconfig")]
    rejected_alternatives = {
        feature_imports_in_the_engine = "The engine could not run ast-grep for a caller other than lint."
    }
}

ael.Decision("build_packs_in_one_place") {
    title = "Build packs in one place"
    statement = "Selected packs are built only through build_packs, the only caller of build_pack."
    rationale = "A second build loop drifted from the first: validate_pack_selection skipped checks that lint enforces (#247)."
    governs = [ref.component("packs").operation("build_packs"), ref.invariant("packs_built_in_one_place")]
    motivated_by = [ref.invariant("packs_built_in_one_place")]
    rejected_alternatives = {
        per_command_build_loop = "Each command's own loop over build_pack accepted selections that lint then refused (#247)."
    }
}

impl.Bind(ref.component("cli")) {
    owns = [
        impl.glob("rulepack/__init__.py"),
        impl.glob("rulepack/__main__.py"),
        impl.glob("rulepack/cli/**"),
    ]
}

impl.Bind(ref.component("config")) { owns = [impl.glob("rulepack/config/**")] }

impl.Bind(ref.component("engine")) { owns = [impl.glob("rulepack/engine/**")] }

impl.Bind(ref.component("errors")) { owns = [impl.glob("rulepack/errors.py")] }

impl.Bind(ref.component("hook")) { owns = [impl.glob("rulepack/hook/**")] }

impl.Bind(ref.component("init")) { owns = [impl.glob("rulepack/init.py")] }

impl.Bind(ref.component("lint")) { owns = [impl.glob("rulepack/lint/**")] }

impl.Bind(ref.component("packs")) { owns = [impl.glob("rulepack/packs/**")] }

impl.Bind(ref.component("rules")) { owns = [impl.glob("rulepack/rules/**")] }

impl.Bind(ref.component("scripts")) { owns = [impl.glob("scripts/**")] }

impl.Bind(ref.component("sgconfig")) { owns = [impl.glob("rulepack/sgconfig.py")] }

impl.Bind(ref.component("utils")) { owns = [impl.glob("rulepack/utils/**")] }

impl.Bind(ref.component("verify")) { owns = [impl.glob("rulepack/verify/**")] }

impl.Bind(ref.component("packs").operation("build_packs")) {
    code = [impl.symbol("SourceCatalog::build_packs", file="rulepack/packs/catalog/building.py")]
}

impl.Bind(ref.invariant("packs_built_in_one_place")) {
    verified_by = [
        impl.symbol("test_add_preserves_files_when_the_source_cannot_build_the_pack"),
        impl.symbol("test_add_and_source_lint_report_the_same_error_when_a_listed_pack_cannot_build"),
    ]
}

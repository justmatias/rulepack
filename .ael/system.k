import ael
import ael.impl
import ael.ref

# Components, their boundaries, and what spans several areas.

ONE_WAY = [ref.decision("dependencies_point_one_way")]
CLI_BOUNDARY = [ref.decision("cli_is_a_boundary")]

ael.Requirement("same_checks_everywhere") {
    title = "Same checks everywhere"
    statement = "A repository gets the same findings from the same pinned packs on every machine, in CI and in agent hooks."
}

ael.Invariant("packs_build_through_one_path") {
    title = "Packs build through one path"
    statement = "Every command that accepts a pack selection builds it through SourceCatalog.build_packs, so no command saves a selection that lint would refuse."
    category = "consistency"
    scope = [ref.component("packs"), ref.component("verify")]
}

ael.Decision("dependencies_point_one_way") {
    title = "Dependencies point one way"
    statement = "Dependencies run from the CLI through the features to config, sgconfig, engine and utils, and never point back."
    rationale = "The engine and the settings parser stay usable without the commands that call them."
    governs = [ref.component(name) for name in ["config", "engine", "lint", "packs", "rules", "sgconfig", "utils"]]
}

ael.Decision("cli_is_a_boundary") {
    title = "The CLI is a boundary"
    statement = "Typer and command output stay in the CLI, and feature packages take and return domain values."
    rationale = "Hooks and tests call the features without a terminal."
    description = "CLI handlers turn typed arguments into domain values with the feature packages' own Pydantic validation, and render the results. Feature APIs accept Python or Pydantic values, return results, and raise domain errors. The handler at the CLI entry point reports them, except where lint, packs validate and hook report their own. Hook adapters and timing output write to the terminal themselves."
    governs = [ref.component("cli")]
}

ael.Component("typer") { title = "Typer", statement = "Parses command-line arguments and renders help.", external = True }
ael.Component("rich") { title = "Rich", statement = "Comes with Typer to style terminal output, which rulepack turns off and never imports.", external = True }

ael.Component("cli") {
    implements = [ref.interface("cli_commands"), ref.interface("lint_json")]
    title = "CLI"
    statement = "Parses arguments, calls one feature and renders its result."
    uses = [ael.Use(ref.component(n)) { purpose = "Runs and renders the feature" } for n in ["config", "errors", "hook", "init", "lint", "packs", "rules", "utils", "verify", "typer"]]
}

ael.Component("config") {
    implements = [ref.interface("project_files")]
    title = "Config"
    statement = "Finds and validates the project settings."
    uses = [ael.Use(ref.component(n)) { purpose = "Shared helpers" } for n in ["errors", "utils"]]
    forbids = [ael.Forbid(ref.component(n)) { per = ONE_WAY } for n in ["engine", "hook", "init", "lint", "packs", "rules", "verify"]] + [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("engine") {
    title = "Engine"
    statement = "Runs ast-grep and decodes its output."
    uses = [ael.Use(ref.component("utils")) { purpose = "Process deadlines and text helpers" }]
    forbids = [ael.Forbid(ref.component(n)) { per = ONE_WAY } for n in ["config", "errors", "hook", "init", "lint", "packs", "rules", "sgconfig", "verify"]] + [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("errors") {
    title = "Errors"
    statement = "Defines the errors a command reports without a traceback."
    forbids = [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("hook") {
    implements = [ref.interface("agent_hook_protocol")]
    satisfies = [ref.requirement("report_new_findings_to_agents")]
    preserves = [ref.invariant("hook_failure_does_not_block")]
    title = "Hook"
    statement = "Scans the files an agent edited and reports new findings to that agent."
    uses = [ael.Use(ref.component(n)) { purpose = "Scans edited files" } for n in ["config", "engine", "errors", "lint", "utils"]]
    forbids = [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("init") {
    title = "Init"
    statement = "Writes the starter configuration when none applies."
    uses = [ael.Use(ref.component("config")) { purpose = "Finds an existing configuration" }]
    forbids = [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("lint") {
    title = "Lint"
    statement = "Selects the files to scan and decides whether findings fail the run."
    satisfies = [ref.requirement("same_checks_everywhere")]
    preserves = [ref.invariant("scan_modes_agree")]
    uses = [ael.Use(ref.component(n)) { purpose = "Runs the selected checks" } for n in ["config", "engine", "errors", "rules", "utils"]]
    forbids = [ael.Forbid(ref.component(n)) { per = ONE_WAY } for n in ["hook", "verify"]] + [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("packs") {
    implements = [ref.interface("pack_manifest")]
    title = "Packs"
    statement = "Resolves, locks, fetches and builds the packs a project selects."
    satisfies = [ref.requirement("same_checks_everywhere")]
    preserves = [ref.invariant("locked_commit_supplies_packs"), ref.invariant("source_git_leaves_caller_repository")]
    uses = [ael.Use(ref.component(n)) { purpose = "Reads settings and rule files" } for n in ["config", "errors", "sgconfig", "utils"]]
    forbids = [ael.Forbid(ref.component(n)) { per = ONE_WAY } for n in ["init", "lint", "rules", "verify"]] + [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("rules") {
    title = "Rules"
    statement = "Combines pack, project and personal checks into one ast-grep configuration."
    uses = [ael.Use(ref.component(n)) { purpose = "Loads and inspects the checks" } for n in ["config", "engine", "errors", "packs", "sgconfig", "utils"]]
    forbids = [ael.Forbid(ref.component(n)) { per = ONE_WAY } for n in ["lint", "verify"]] + [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("scripts") {
    title = "Maintainer scripts"
    statement = "Profiles lint latency and checks the test layout, outside the installed package."
    uses = [ael.Use(ref.component(n)) { purpose = "Times the engine" } for n in ["engine", "utils"]]
}

ael.Component("sgconfig") {
    title = "ast-grep files"
    statement = "Reads ast-grep rule files and sgconfig.yml for every feature that needs them."
    rationale = "It is a single module at the package root because packs, rules and verify all read ast-grep files through it. Depending only on config and utils lets any feature import it without a cycle."
    uses = [ael.Use(ref.component(n)) { purpose = "Config errors and shared models" } for n in ["config", "errors", "utils"]]
    forbids = [ael.Forbid(ref.component(n)) { per = ONE_WAY } for n in ["engine", "hook", "init", "lint", "packs", "rules", "verify"]] + [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("utils") {
    title = "Utilities"
    statement = "Holds the Git, path, text and file helpers the other packages share."
    forbids = [ael.Forbid(ref.component(n)) { per = ONE_WAY } for n in ["config", "engine", "errors", "hook", "init", "lint", "packs", "rules", "sgconfig", "verify"]] + [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Component("verify") {
    satisfies = [ref.requirement("validate_packs_before_publishing")]
    title = "Verify"
    statement = "Validates a pack source with the same build the loader uses."
    preserves = [ref.invariant("packs_build_through_one_path")]
    uses = [ael.Use(ref.component(n)) { purpose = "Builds and tests the source" } for n in ["config", "engine", "lint", "packs", "sgconfig"]]
    forbids = [ael.Forbid(ref.component(n)) { per = CLI_BOUNDARY } for n in ["cli", "typer", "rich"]]
}

ael.Decision("one_way_per_setting") {
    title = "One way per setting"
    statement = "Each setting has exactly one place, and a removed setting is an error that is never migrated."
    rationale = "Every alternative configuration path has to be documented, tested and kept consistent (#535 to #545)."
    governs = [ref.component("config"), ref.component("cli")]
}

ael.Decision("ast_grep_yaml_through_sgconfig") {
    title = "Read ast-grep YAML in sgconfig"
    statement = "Every package reads ast-grep YAML through rulepack.sgconfig, which follows YAML 1.2 like ast-grep."
    rationale = "PyYAML's default YAML 1.1 loader turned an unquoted on into a boolean and crashed lint (#156)."
    governs = [ref.component(name) for name in ["sgconfig", "packs", "rules", "verify"]]
}

ael.Decision("commands_load_on_demand") {
    title = "Commands load on demand"
    statement = "The CLI imports only the command being run."
    rationale = "Importing every command made even --version pay for all features (#611)."
    governs = [ref.component("cli")]
}

ael.Decision("settings_without_pydantic_settings") {
    title = "Settings without pydantic-settings"
    statement = "rulepack.utils.settings reads the environment into a Pydantic BaseModel."
    rationale = "Importing pydantic-settings for two variables was the largest startup cost of every command and agent hook (#638)."
    governs = [ref.component("utils")]
    rejected_alternatives = {pydantic_settings = "Every command and hook paid for its import."}
}

ael.Decision("environment_read_in_one_place") {
    title = "Read the environment in one place"
    statement = "All reads of the process environment go through rulepack/utils/environment.py, never directly through os.environ or os.getenv."
    description = "The local check no-direct-environ-access enforces it by failing os.environ, os.getenv and from-os imports under rulepack/ outside rulepack/utils/environment.py; AEL does not. Use the helpers in rulepack.utils.environment, or add one there."
    rationale = "Scattered reads hide what the environment changes."
    governs = [ref.component(name) for name in ["cli", "config", "engine", "errors", "hook", "init", "lint", "packs", "rules", "sgconfig", "utils", "verify"]]
}

ael.Decision("strict_internal_models") {
    title = "Strict models inside rulepack"
    statement = "Models of rulepack's own values and files reject unknown fields, while models of the environment, agent payloads, hook files, ast-grep files and output, and saved session state tolerate them."
    rationale = "A misspelled argument was silently ignored in packages that could not import rulepack.config (#711)."
    governs = [ref.component(name) for name in ["utils", "engine", "hook"]]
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

impl.Bind(ref.component("typer")) { packages = ["typer"] }
impl.Bind(ref.component("rich")) { packages = ["rich"] }
impl.Bind(ref.component("cli")) { owns = [impl.glob("rulepack/__init__.py"), impl.glob("rulepack/__main__.py"), impl.glob("rulepack/cli/**")] }
impl.Bind(ref.component("errors")) { owns = [impl.glob("rulepack/errors.py")] }
impl.Bind(ref.component("init")) { owns = [impl.glob("rulepack/init.py")] }
impl.Bind(ref.component("sgconfig")) { owns = [impl.glob("rulepack/sgconfig.py")] }
impl.Bind(ref.component("scripts")) { owns = [impl.glob("scripts/**"), impl.glob("lint/**/*.py")] }
impl.Bind(ref.component("config")) { owns = [impl.glob("rulepack/config/**")] }
impl.Bind(ref.component("engine")) { owns = [impl.glob("rulepack/engine/**")] }
impl.Bind(ref.component("hook")) { owns = [impl.glob("rulepack/hook/**")] }
impl.Bind(ref.component("lint")) { owns = [impl.glob("rulepack/lint/**")] }
impl.Bind(ref.component("packs")) { owns = [impl.glob("rulepack/packs/**")] }
impl.Bind(ref.component("rules")) { owns = [impl.glob("rulepack/rules/**")] }
impl.Bind(ref.component("utils")) { owns = [impl.glob("rulepack/utils/**")] }
impl.Bind(ref.component("verify")) { owns = [impl.glob("rulepack/verify/**")] }

impl.Bind(ref.invariant("packs_build_through_one_path")) {
    verified_by = [impl.symbol("test_upgrade_saves_nothing_when_the_new_commit_cannot_build_a_selected_pack", purpose = "Publishes an unbuildable pack and asserts upgrade, with and without --dry-run, exits 2 with that error and writes nothing.")]
}

import itertools
from pathlib import Path

from rulepack.sgconfig import Sgconfig

from .selection import RuleSelection

_HTML = ("html", "htm", "xhtml")

# The files ast-grep 0.51 parses for each built-in language, by its aliases:
# the language's own extensions, plus HTML for the languages ast-grep injects
# from `<script>` and `<style>`. Update with an ast-grep minor bump.
_BUILTIN_LANGUAGES: dict[tuple[str, ...], tuple[str, ...]] = {
    ("bash",): (
        "bash",
        "bats",
        "cgi",
        "command",
        "env",
        "fcgi",
        "ksh",
        "sh",
        "tmux",
        "tool",
        "zsh",
    ),
    ("c",): ("c", "h"),
    ("cc", "c++", "cpp", "cxx"): ("cc", "hpp", "cpp", "c++", "hh", "cxx", "cu", "ino"),
    ("cs", "csharp"): ("cs",),
    ("css",): ("css", "scss", *_HTML),
    ("dart",): ("dart",),
    ("ex", "elixir"): ("ex", "exs"),
    ("go", "golang"): ("go",),
    ("hs", "haskell"): ("hs",),
    ("hcl",): ("hcl", "nomad", "tf", "tfvars", "workflow"),
    ("html",): _HTML,
    ("java",): ("java",),
    ("javascript", "js", "jsx"): ("cjs", "js", "mjs", "jsx", *_HTML),
    ("json",): ("json",),
    ("kotlin", "kt"): ("kt", "ktm", "kts"),
    ("lua",): ("lua",),
    ("markdown", "md"): ("markdown", "md"),
    ("nix",): ("nix",),
    ("php",): ("php",),
    ("py", "python"): ("py", "py3", "pyi", "bzl", "bazel"),
    ("rb", "ruby"): ("rb", "rbw", "gemspec"),
    ("rs", "rust"): ("rs",),
    ("scala",): ("scala", "sc", "sbt"),
    ("sol", "solidity"): ("sol",),
    ("swift",): ("swift",),
    ("tsx",): ("tsx",),
    ("ts", "typescript"): ("ts", "cts", "mts", *_HTML),
    ("yaml", "yml"): ("yaml", "yml"),
    ("zig",): ("zig",),
}

_BUILTIN_SUFFIXES: dict[str, frozenset[str]] = {
    alias: frozenset(f".{extension}" for extension in extensions)
    for aliases, extensions in _BUILTIN_LANGUAGES.items()
    for alias in aliases
}

# These keys let ast-grep parse files whose extension no language claims.
_FILE_MAPPING_KEYS = {"languageGlobs", "languageInjections"}


def _map_language_suffixes(sgconfig: Sgconfig) -> dict[str, frozenset[str]]:
    """Each language's file suffixes by casefolded name; built-ins win."""
    custom_suffixes = {
        name.casefold(): frozenset(f".{extension}" for extension in language.extensions)
        for name, language in (sgconfig.custom_languages or {}).items()
        if language.extensions
    }
    return custom_suffixes | _BUILTIN_SUFFIXES


def _collect_rule_languages(selection: RuleSelection) -> set[str]:
    languages = (
        document.body.get("language") for document in selection.iter_active_documents()
    )
    return {
        language.casefold()
        for language in languages
        if isinstance(language, str) and language
    }


def rule_file_extensions(
    selection: RuleSelection, sgconfig: Sgconfig
) -> frozenset[str] | None:
    """Extensions targeted scans keep, or None when filtering should not apply.

    Returns None when no active rule names a language, when a language is
    unknown, or when the sgconfig maps files to languages by glob or injection,
    so callers keep every targeted file.
    """
    if _FILE_MAPPING_KEYS & (sgconfig.model_extra or {}).keys():
        return None
    languages = _collect_rule_languages(selection)
    known = _map_language_suffixes(sgconfig)
    if not languages or not languages <= known.keys():
        return None
    return frozenset(
        itertools.chain.from_iterable(known[language] for language in languages)
    )


def keep_targeted_files(
    files: list[Path], extensions: frozenset[str] | None
) -> list[Path]:
    """Files a targeted scan should keep for the active rule languages."""
    if extensions is None:
        return files
    return [path for path in files if path.suffix in extensions]

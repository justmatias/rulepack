from collections.abc import Iterable
from pathlib import Path

from rulepack.sgconfig import CustomLanguage, Sgconfig

from .selection import RuleSelection

# ast-grep 0.51 aliases and undotted extensions; update with a minor bump.

_LANGUAGE_EXTENSIONS: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (
        ("bash",),
        (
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
    ),
    (("c",), ("c", "h")),
    (
        ("cc", "c++", "cpp", "cxx"),
        ("cc", "hpp", "cpp", "c++", "hh", "cxx", "cu", "ino"),
    ),
    (("cs", "csharp"), ("cs",)),
    (("css",), ("css", "scss")),
    (("dart",), ("dart",)),
    (("ex", "elixir"), ("ex", "exs")),
    (("go", "golang"), ("go",)),
    (("hs", "haskell"), ("hs",)),
    (("hcl",), ("hcl", "nomad", "tf", "tfvars", "workflow")),
    (("html",), ("html", "htm", "xhtml")),
    (("java",), ("java",)),
    (("javascript", "js", "jsx"), ("cjs", "js", "mjs", "jsx")),
    (("json",), ("json",)),
    (("kotlin", "kt"), ("kt", "ktm", "kts")),
    (("lua",), ("lua",)),
    (("markdown", "md"), ("markdown", "md")),
    (("nix",), ("nix",)),
    (("php",), ("php",)),
    (("py", "python"), ("py", "py3", "pyi", "bzl", "bazel")),
    (("rb", "ruby"), ("rb", "rbw", "gemspec")),
    (("rs", "rust"), ("rs",)),
    (("scala",), ("scala", "sc", "sbt")),
    (("sol", "solidity"), ("sol",)),
    (("swift",), ("swift",)),
    (("tsx",), ("tsx",)),
    (("ts", "typescript"), ("ts", "cts", "mts")),
    (("yaml", "yml"), ("yaml", "yml")),
    (("zig",), ("zig",)),
)

_BUILTIN: dict[str, frozenset[str]] = {
    alias: frozenset(f".{extension}" for extension in extensions)
    for aliases, extensions in _LANGUAGE_EXTENSIONS
    for alias in aliases
}


def _dotted(extensions: Iterable[str]) -> frozenset[str]:
    return frozenset(
        extension if extension.startswith(".") else f".{extension}"
        for extension in extensions
    )


def _extensions_for_language(
    language: str, custom_languages: dict[str, CustomLanguage] | None
) -> frozenset[str] | None:
    builtin = _BUILTIN.get(language.casefold())
    if builtin is not None:
        return builtin
    if custom_languages is None:
        return None
    for name, language_config in custom_languages.items():
        if name.casefold() == language.casefold():
            return (
                _dotted(language_config.extensions)
                if language_config.extensions
                else None
            )
    return None


def _mapping_language(body: dict[object, object]) -> str | None:
    language = body.get("language")
    return language if isinstance(language, str) and language else None


def _active_languages(selection: RuleSelection) -> Iterable[str]:
    for _, document in selection.project_checks:
        if document.id in selection.local_ids:
            language = _mapping_language(document.body)
            if language is not None:
                yield language
    for check_id in selection.selected:
        language = _mapping_language(selection.build_pack_check_body(check_id))
        if language is not None:
            yield language
    for documents in selection.user_checks:
        for document in documents:
            language = _mapping_language(document.body)
            if language is not None:
                yield language


def rule_file_extensions(
    selection: RuleSelection, sgconfig: Sgconfig | None = None
) -> frozenset[str] | None:
    """Extensions targeted scans keep, or None when filtering should not apply.

    Returns None when no active rule names a language, or when a language is
    unknown, so callers keep every targeted file.
    """
    custom = None if sgconfig is None else sgconfig.custom_languages
    extensions: set[str] = set()
    saw_language = False
    for language in _active_languages(selection):
        saw_language = True
        mapped = _extensions_for_language(language, custom)
        if mapped is None:
            return None
        extensions |= mapped
    if not saw_language:
        return None
    return frozenset(extensions)


def keep_targeted_files(
    files: list[Path], extensions: frozenset[str] | None
) -> list[Path]:
    """Files a targeted scan should keep for the active rule languages."""
    if extensions is None:
        return files
    return [path for path in files if path.suffix in extensions]

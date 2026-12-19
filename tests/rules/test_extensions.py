from pathlib import Path

from rulepack.rules import keep_targeted_files
from rulepack.rules.extensions import rule_file_extensions
from rulepack.sgconfig import CustomLanguage, Sgconfig

from .helpers import build_language_selection, build_rule_document, build_selection


def test_rule_file_extensions_map_aliases_when_rules_use_python_and_bash() -> None:
    selection = build_language_selection("Python", "bash")

    assert rule_file_extensions(selection, Sgconfig()) == frozenset({
        ".py",
        ".py3",
        ".pyi",
        ".bzl",
        ".bazel",
        ".bash",
        ".bats",
        ".cgi",
        ".command",
        ".env",
        ".fcgi",
        ".ksh",
        ".sh",
        ".tmux",
        ".tool",
        ".zsh",
    })


def test_rule_file_extensions_include_html_when_html_injects_the_language(
    html_injected_language: str,
) -> None:
    selection = build_language_selection(html_injected_language)

    extensions = rule_file_extensions(selection, Sgconfig())

    assert extensions is not None
    assert {".html", ".htm", ".xhtml"} <= extensions


def test_rule_file_extensions_use_custom_extensions_when_language_is_custom() -> None:
    language = CustomLanguage(library_path=Path("sample.so"), extensions=["smp"])
    sgconfig = Sgconfig(custom_languages={"sample": language})

    assert rule_file_extensions(
        build_language_selection("sample"), sgconfig
    ) == frozenset({".smp"})


def test_rule_file_extensions_are_unset_when_custom_language_has_no_extensions() -> (
    None
):
    language = CustomLanguage(library_path=Path("sample.so"))
    sgconfig = Sgconfig(custom_languages={"sample": language})

    assert rule_file_extensions(build_language_selection("sample"), sgconfig) is None


def test_rule_file_extensions_are_unset_when_custom_languages_do_not_match() -> None:
    other = CustomLanguage(library_path=Path("other.so"), extensions=["oth"])
    sgconfig = Sgconfig(custom_languages={"other": other})

    assert rule_file_extensions(build_language_selection("sample"), sgconfig) is None


def test_rule_file_extensions_are_unset_when_sgconfig_maps_files_to_languages(
    file_mapping_sgconfig: Sgconfig,
) -> None:
    selection = build_language_selection("python")

    assert rule_file_extensions(selection, file_mapping_sgconfig) is None


def test_rule_file_extensions_are_unset_when_a_language_is_unknown() -> None:
    selection = build_language_selection("not-a-language")

    assert rule_file_extensions(selection, Sgconfig()) is None


def test_rule_file_extensions_are_unset_when_there_are_no_rules() -> None:
    assert rule_file_extensions(build_language_selection(), Sgconfig()) is None


def test_rule_file_extensions_are_unset_when_no_rule_names_a_language() -> None:
    selection = build_selection(
        project_documents=[build_rule_document("project-rule")],
        pack_documents=[build_rule_document("pack-rule")],
        user_documents=[build_rule_document("user-rule")],
    )

    assert rule_file_extensions(selection, Sgconfig()) is None


def test_rule_file_extensions_include_pack_and_personal_languages_when_present() -> (
    None
):
    selection = build_selection(
        pack_documents=[build_rule_document("pack-rule", "Rust")],
        user_documents=[build_rule_document("user-rule", "Go")],
    )

    assert rule_file_extensions(selection, Sgconfig()) == frozenset({".rs", ".go"})


def test_keep_targeted_files_drops_other_suffixes_when_given_extensions() -> None:
    files = [Path("a.py"), Path("notes.md"), Path("b.js")]

    assert keep_targeted_files(files, frozenset({".py"})) == [Path("a.py")]


def test_keep_targeted_files_keeps_every_file_when_extensions_are_unset() -> None:
    files = [Path("a.py"), Path("notes.md")]

    assert keep_targeted_files(files, None) == files

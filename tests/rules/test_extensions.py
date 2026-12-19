from pathlib import Path

from rulepack.rules.extensions import keep_targeted_files, rule_file_extensions
from rulepack.sgconfig import CustomLanguage, Sgconfig

from .helpers import build_language_selection, build_rule_document, build_selection


def test_rule_file_extensions_map_aliases_when_rules_use_python_and_javascript() -> (
    None
):
    assert rule_file_extensions(build_language_selection("Python", "js")) == frozenset({
        ".py",
        ".py3",
        ".pyi",
        ".bzl",
        ".bazel",
        ".cjs",
        ".js",
        ".mjs",
        ".jsx",
    })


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


def test_rule_file_extensions_are_unset_when_a_language_is_unknown() -> None:
    assert rule_file_extensions(build_language_selection("not-a-language")) is None


def test_rule_file_extensions_are_unset_when_no_rule_names_a_language() -> None:
    assert rule_file_extensions(build_language_selection()) is None
    assert (
        rule_file_extensions(
            build_selection(project_documents=[build_rule_document("bare")])
        )
        is None
    )


def test_rule_file_extensions_include_pack_and_personal_languages_when_present() -> (
    None
):
    selection = build_selection(
        pack_documents=[build_rule_document("pack-rule", "Rust")],
        user_documents=[build_rule_document("user-rule", "Go")],
    )

    assert rule_file_extensions(selection) == frozenset({".rs", ".go"})


def test_rule_file_extensions_are_unset_when_active_rules_omit_a_language() -> None:
    selection = build_selection(
        pack_documents=[build_rule_document("pack-rule")],
        user_documents=[build_rule_document("user-rule")],
    )

    assert rule_file_extensions(selection) is None


def test_keep_targeted_files_filters_when_an_extension_set_is_given() -> None:
    files = [Path("a.py"), Path("notes.md"), Path("b.js")]

    assert keep_targeted_files(files, frozenset({".py"})) == [Path("a.py")]
    assert keep_targeted_files(files, None) == files

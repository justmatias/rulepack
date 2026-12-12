from collections.abc import Callable
from copy import deepcopy

import tomlkit
from tomlkit import TOMLDocument

from rulepack.config import CONFIG_FILE_NAME, PackReference, PackSource, ResolvedConfig
from rulepack.utils import write_text_atomically


def edit_config(
    config: ResolvedConfig, transform: Callable[[TOMLDocument], TOMLDocument]
) -> None:
    path = config.file or config.root / CONFIG_FILE_NAME
    document = tomlkit.parse(
        path.read_bytes().decode("utf-8") if path.is_file() else ""
    )
    updated = transform(document)
    write_text_atomically(path=path, text=updated.as_string())


def add_selection(
    *,
    document: TOMLDocument,
    missing: list[PackReference],
    sources: dict[str, PackSource],
) -> TOMLDocument:
    document = deepcopy(document)
    if sources:
        entries = document.setdefault("sources", tomlkit.table())
        for name in sorted(sources):
            entry = tomlkit.inline_table()
            entry.update(sources[name].model_dump())
            entries[name] = entry
    if missing:
        document.setdefault("packs", tomlkit.array()).extend([
            reference.qualified for reference in missing
        ])
    return document


def remove_selection(
    *, document: TOMLDocument, removed: set[PackReference], unused: set[str]
) -> TOMLDocument:
    document = deepcopy(document)
    packs = document["packs"]
    qualified = {reference.qualified for reference in removed}
    for index in reversed(range(len(packs))):
        if packs[index] in qualified:
            del packs[index]
    for name in unused:
        del document["sources"][name]
    return document


def update_refs(document: TOMLDocument, refs: dict[str, str]) -> TOMLDocument:
    document = deepcopy(document)
    for name, ref in refs.items():
        document["sources"][name]["ref"] = ref
    return document

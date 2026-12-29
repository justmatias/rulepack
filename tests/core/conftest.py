from pathlib import Path

import pytest

from rulepack.core.models.packs import (
    Manifest,
    ManifestPack,
    SourceCatalog,
    SourceChecks,
)
from tests.helpers.pure import build_rule_document


@pytest.fixture
def empty_catalog(tmp_path: Path) -> SourceCatalog:
    """A source with no pack and no check."""
    return SourceCatalog(
        root=tmp_path,
        manifest=Manifest(),
        discovered=SourceChecks(checks={}, test_directories=()),
    )


@pytest.fixture
def listed_catalog(empty_catalog: SourceCatalog) -> SourceCatalog:
    """A source whose pack `core` ships sample-error."""
    return empty_catalog.model_copy(
        update={
            "manifest": Manifest(packs={"core": ManifestPack(checks=["sample-error"])}),
            "discovered": SourceChecks(
                checks={"sample-error": build_rule_document("sample-error")},
                test_directories=(),
            ),
        }
    )

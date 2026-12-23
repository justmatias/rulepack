import shutil
from pathlib import Path

from tests.helpers import SAMPLE_CHECKS, write_source


def add_unlisted_check(source_work: Path) -> None:
    shutil.copy(
        SAMPLE_CHECKS / "rules" / "sample-warning.yml", source_work / "lint" / "rules"
    )


def mark_unlisted_check_private(source_work: Path) -> None:
    add_unlisted_check(source_work)
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"]},
        manifest='private = ["sample-warning"]\n',
    )

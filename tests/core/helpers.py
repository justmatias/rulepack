from pathlib import Path

from tests.helpers.integration import add_unlisted_check, write_source


def mark_unlisted_check_private(source_work: Path) -> None:
    add_unlisted_check(source_work)
    write_source(
        root=source_work,
        packs={"python-core": ["sample-error"]},
        manifest='private = ["sample-warning"]\n',
    )

import argparse
import logging
import sys
from pathlib import Path

import yaml

from rulepack.config import resolve_config
from rulepack.errors import OperationalError
from rulepack.lint import LintRun, OutputFormat, run_lint_scan, select_scan
from rulepack.rules import find_user_rules
from rulepack.utils import measure_phase

from .session import HookScan
from .state import normalize_file_key

logger = logging.getLogger(__name__)


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="rulepack.hook.scan_worker")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--changed", action="store_true")
    selection.add_argument("--files", nargs="+", metavar="FILE")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    arguments = parse_arguments(argv)
    try:
        with measure_phase("config"):
            config = resolve_config()
        files = (
            None
            if arguments.files is None
            else [Path(name) for name in arguments.files]
        )
        selection = select_scan(
            config=config,
            files=files,
            changed=arguments.changed,
            staged=False,
            base_ref=None,
        )
        run = LintRun(
            config=config,
            selection=selection,
            output=OutputFormat.JSON_DETAILS,
        )
        scan = run_lint_scan(run, user_rules=find_user_rules())
    except (OperationalError, yaml.YAMLError, OSError) as error:
        logger.error("rulepack lint: %s", error)
        return 2
    scanned_files = {
        normalize_file_key(path, root=run.config.root)
        for path in run.selection.files or []
    }
    result = HookScan(files=scanned_files, **scan.model_dump())
    sys.stdout.buffer.write(result.model_dump_json().encode())
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raise SystemExit(main())

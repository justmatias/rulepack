import argparse
import importlib
import sys


def main(arguments: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="rulepack version", description="Print the installed Rulepack version."
    )
    parser.parse_args(arguments)
    metadata = importlib.import_module("importlib.metadata")
    sys.stdout.write(f"rulepack {metadata.version('rulepack')}\n")
    return 0


class PrintVersion(argparse.Action):
    # argparse calls an action with positional arguments.
    # ast-grep-ignore: review-keyword-only-parameters
    def __call__(
        self,
        parser: argparse.ArgumentParser,
        namespace: argparse.Namespace,
        values: object,
        option_string: str | None = None,
    ) -> None:
        parser.exit(main([]))

import argparse
import importlib
import sys


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="rulepack version", description="Print the installed Rulepack version."
    )
    parser.parse_args(argv)
    metadata = importlib.import_module("importlib.metadata")
    sys.stdout.write(f"rulepack {metadata.version('rulepack')}\n")
    return 0

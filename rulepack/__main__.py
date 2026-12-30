# Only subprocesses run this module, and coverage does not measure them.
if __name__ == "__main__":  # pragma: no cover
    import sys

    from rulepack.adapters.cli import main

    sys.exit(main())

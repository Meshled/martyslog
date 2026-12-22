"""Entry point: python -m martyslog <events> -> verifier CLI.
                 python -m martyslog report <events> [--format md|json] -> report.

Backward compatible: a bare invocation (no subcommand) runs the verifier.
The `report` subcommand generates the Phase 2C witness report and exits
non-success if verification failed (fail-visible).
"""
import sys

from .verify import main as verify_main


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] == "report":
        from .report import main as report_main
        return report_main(argv[1:])
    return verify_main(argv)


if __name__ == "__main__":
    sys.exit(main())

"""Entry point: python -m martyslog -> verifier CLI."""
import sys

from .verify import main

if __name__ == "__main__":
    sys.exit(main())

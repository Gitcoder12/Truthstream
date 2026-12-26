"""Command-line entrypoint for local TruthStream verification."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence

from truthstream.models import StreamItem
from truthstream.pipeline import VerificationPipeline

_EPILOG = """examples:
  truthstream "Country X has banned AI systems."
  truthstream --source demo "Recent research on multilingual misinformation is rising."
  echo "The moon has a new public library." | truthstream --compact

Note: The default retriever uses an in-memory demo dataset (provenance: demo_or_incomplete).
"""


def build_parser() -> argparse.ArgumentParser:
    """Build the TruthStream CLI argument parser."""

    parser = argparse.ArgumentParser(
        prog="truthstream",
        description="Verify factual claims in text using TruthStream's MVP pipeline.",
        epilog=_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "text",
        nargs="?",
        help="Text to analyze for factual claims. Pass '-' or omit to read from stdin.",
    )
    parser.add_argument(
        "--source",
        default=None,
        help="Optional label for the incoming text source.",
    )
    parser.add_argument(
        "--pretty",
        action="store_true",
        help="Pretty-print JSON output (enabled by default).",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Emit compact single-line JSON output.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="truthstream 0.1.0",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the TruthStream CLI."""

    parser = build_parser()
    args = parser.parse_args(argv)

    if args.text is None:
        if sys.stdin.isatty():
            parser.error(
                "provide text as an argument or pipe text via stdin "
                '(e.g. truthstream "Country X has banned AI systems.")'
            )
        raw_text = sys.stdin.read()
    elif args.text == "-":
        raw_text = sys.stdin.read()
    else:
        raw_text = args.text

    try:
        item = StreamItem(text=raw_text, source=args.source)
    except ValueError as exc:
        parser.error(str(exc))

    results = VerificationPipeline().verify(item)
    indent = None if args.compact else 2
    print(json.dumps([result.to_dict() for result in results], indent=indent))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

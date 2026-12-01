"""Command line report: python -m finance FILE --currency USD"""

import argparse
import json
import sys
from pathlib import Path

from pydantic import ValidationError
from pydantic_core import to_jsonable_python

from finance.engine import build_report
from finance.models import CalculationError, ReportConfig
from finance.render import to_markdown


def main() -> int:
    parser = argparse.ArgumentParser(prog="python -m finance")
    parser.add_argument("file", type=Path)
    parser.add_argument("--currency")
    parser.add_argument("--date-format")
    parser.add_argument("--map", action="append", default=[], metavar="FIELD=COLUMN")
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args()

    try:
        config = ReportConfig(
            currency=args.currency,
            date_format=args.date_format,
            column_mapping=dict(item.split("=", 1) for item in args.map),
        )
        report = to_jsonable_python(build_report(args.file.read_bytes(), args.file.name, config))
    except (CalculationError, ValidationError, ValueError, OSError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    print(json.dumps(report, indent=2) if args.format == "json" else to_markdown(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())

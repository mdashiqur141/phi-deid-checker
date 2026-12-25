"""Command line: `python -m phi_deid_checker scan FILE` / `... rules`."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checker import DEFAULT_MIN_RATE, format_text, scan_file
from .rules import SAFE_HARBOR_CATEGORIES, VALUE_RULES

EXIT_CODES = {"PASS": 0, "REVIEW": 1, "FAIL": 2}


def build_parser() -> argparse.ArgumentParser:
    """Argument parser for the two sub-commands."""
    parser = argparse.ArgumentParser(
        prog="phi_deid_checker",
        description="Screen a CSV for likely HIPAA Safe Harbor identifiers before sharing it.")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="scan a CSV or CSV.GZ file")
    scan.add_argument("file", help="path to the table")
    scan.add_argument("--min-rate", type=float, default=DEFAULT_MIN_RATE,
                      help="share of non-empty values at which a rule fails (default 0.01)")
    scan.add_argument("--format", choices=["text", "json", "csv"], default="text")
    scan.add_argument("--out", help="write the report to this file instead of stdout")
    scan.add_argument("--fail-on", choices=["fail", "review"], default="fail",
                      help="lowest status that gives a non-zero exit code (default fail)")
    sub.add_parser("rules", help="print the rule list")
    return parser


def rules_text() -> str:
    """The documented rule list."""
    lines = ["Value rules (strict = one match fails the column):"]
    for rule in VALUE_RULES:
        strict = " [strict]" if rule.strict else ""
        lines.append(f"  {rule.rule_id:16s} {rule.category}  {rule.description}{strict}")
    lines.append("  unique_code      R  Near-unique code-like values (review only)")
    lines.append("")
    lines.append("Safe Harbor categories, 45 CFR 164.514(b)(2)(i):")
    lines.extend(f"  {key}  {name}" for key, name in SAFE_HARBOR_CATEGORIES.items())
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and return the process exit code."""
    args = build_parser().parse_args(argv)
    if args.command == "rules":
        print(rules_text())
        return 0
    report = scan_file(args.file, min_rate=args.min_rate)
    if args.format == "json":
        text = json.dumps(report.to_dict(), indent=2)
    elif args.format == "csv":
        text = report.to_frame().to_csv(index=False, lineterminator="\n")
    else:
        text = format_text(report)
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"{report.status}: report written to {args.out}")
    else:
        sys.stdout.write(text + "\n")
    code = EXIT_CODES[report.status]
    return code if (args.fail_on == "review" or code == 2) else 0


if __name__ == "__main__":
    raise SystemExit(main())

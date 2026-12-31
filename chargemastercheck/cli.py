"""Command line entry point for chargemastercheck."""

from __future__ import annotations

import argparse
import datetime as dt
import sys
from typing import Optional, Sequence

from . import __version__, codes
from .check import ChargeError, build_report, parse_date, read_rows
from .render import build_html, render_csv, render_json, render_text

FAIL_LEVELS = ("error", "warning", "never")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chargemastercheck",
        description="Review a hospital chargemaster before its prices reach a claim.",
    )
    parser.add_argument("chargemaster", nargs="?", help="CSV of chargemaster lines")
    parser.add_argument("--as-of", dest="as_of", metavar="YYYY-MM-DD",
                        help="treat this date as today (default: the real today)")
    parser.add_argument("--stale-years", type=int, default=3, metavar="N",
                        help="warn when a price has not been reviewed in this many years (default: 3)")
    parser.add_argument("--outlier-factor", type=float, default=4.0, metavar="X",
                        help="warn when a price is this many times its department median (default: 4)")
    parser.add_argument("--format", choices=("text", "json", "csv"), default="text",
                        help="what to print to stdout (default: text)")
    parser.add_argument("--html", metavar="PATH",
                        help="also write a self-contained HTML dashboard to PATH")
    parser.add_argument("--fail-on", choices=FAIL_LEVELS, default="error",
                        help="exit 1 when a finding at this level exists (default: error)")
    parser.add_argument("--list-revenue-codes", action="store_true",
                        help="print the revenue code table and exit")
    parser.add_argument("--quiet", action="store_true",
                        help="print nothing on success, only the exit code")
    parser.add_argument("--version", action="version", version=f"chargemastercheck {__version__}")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_revenue_codes:
        for code, label in codes.all_revenue_codes():
            print(f"{code}  {label}")
        return 0

    if not args.chargemaster:
        parser.print_usage(sys.stderr)
        print("chargemastercheck: error: a chargemaster CSV is required", file=sys.stderr)
        return 2

    try:
        as_of = parse_date(args.as_of) if args.as_of else dt.date.today()
    except ValueError as exc:
        print(f"chargemastercheck: error: {exc}", file=sys.stderr)
        return 2

    if args.stale_years < 0:
        print("chargemastercheck: error: --stale-years cannot be negative", file=sys.stderr)
        return 2
    if args.outlier_factor <= 0:
        print("chargemastercheck: error: --outlier-factor must be above zero", file=sys.stderr)
        return 2

    try:
        rows = read_rows(args.chargemaster)
    except (OSError, ChargeError) as exc:
        print(f"chargemastercheck: error: {exc}", file=sys.stderr)
        return 2

    report = build_report(rows, as_of=as_of, stale_years=args.stale_years, outlier_factor=args.outlier_factor)
    counts = report.counts()

    if not args.quiet:
        if args.format == "json":
            print(render_json(report))
        elif args.format == "csv":
            sys.stdout.write(render_csv(report))
        else:
            print(render_text(report))

    if args.html:
        try:
            with open(args.html, "w", encoding="utf-8") as handle:
                handle.write(build_html(report, source=args.chargemaster))
        except OSError as exc:
            print(f"chargemastercheck: error: could not write {args.html}: {exc}", file=sys.stderr)
            return 2
        if not args.quiet:
            print(f"\ndashboard written to {args.html}")

    if args.fail_on == "never":
        return 0
    if args.fail_on == "warning":
        return 1 if (counts.get("error", 0) or counts.get("warning", 0)) else 0
    return 1 if counts.get("error", 0) else 0

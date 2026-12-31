"""Command line behaviour, exit codes and the example file."""

from __future__ import annotations

import contextlib
import csv
import datetime as dt
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest

from chargemastercheck import __version__, codes
from chargemastercheck.check import build_report
from chargemastercheck.cli import build_parser, main

HEADER = ["cpt", "description", "revenue_code", "price", "effective_date", "department", "type", "note"]
CLEAN = ["99213", "Office visit", "0510", "145.00", "2026-01-01", "Clinic", "facility", ""]
BAD = ["7104", "Short code", "0320", "85.00", "2026-02-01", "Radiology", "facility", ""]
WARN = ["99214", "Office visit", "0510", "215.00", "2019-01-01", "Clinic", "facility", ""]


class CliCase(unittest.TestCase):
    def write(self, rows):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        writer = csv.writer(handle)
        writer.writerow(HEADER)
        writer.writerows(rows)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(list(args))
        return code, out.getvalue(), err.getvalue()


class ParserTests(unittest.TestCase):
    def test_defaults(self):
        args = build_parser().parse_args(["cm.csv"])
        self.assertEqual(args.format, "text")
        self.assertEqual(args.stale_years, 3)
        self.assertEqual(args.outlier_factor, 4.0)
        self.assertEqual(args.fail_on, "error")

    def test_version_flag(self):
        with self.assertRaises(SystemExit) as caught, contextlib.redirect_stdout(io.StringIO()):
            build_parser().parse_args(["--version"])
        self.assertEqual(caught.exception.code, 0)

    def test_bad_format_rejected(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            build_parser().parse_args(["cm.csv", "--format", "xml"])


class ExitCodeTests(CliCase):
    def test_clean_exits_zero(self):
        code, out, _ = self.run_cli(self.write([CLEAN]), "--as-of", "2026-12-31")
        self.assertEqual(code, 0)
        self.assertIn("clean enough to load", out)

    def test_error_exits_one(self):
        self.assertEqual(self.run_cli(self.write([BAD]), "--as-of", "2026-12-31")[0], 1)

    def test_warning_only_exits_zero(self):
        self.assertEqual(self.run_cli(self.write([WARN]), "--as-of", "2026-12-31")[0], 0)

    def test_fail_on_warning_exits_one(self):
        self.assertEqual(self.run_cli(self.write([WARN]), "--as-of", "2026-12-31", "--fail-on", "warning")[0], 1)

    def test_fail_on_never_exits_zero(self):
        self.assertEqual(self.run_cli(self.write([BAD]), "--as-of", "2026-12-31", "--fail-on", "never")[0], 0)

    def test_missing_file_exits_two(self):
        code, _, err = self.run_cli("/nope/missing.csv")
        self.assertEqual(code, 2)
        self.assertIn("chargemastercheck: error:", err)

    def test_no_argument_exits_two(self):
        code, _, err = self.run_cli()
        self.assertEqual(code, 2)
        self.assertIn("chargemaster CSV is required", err)

    def test_bad_as_of_exits_two(self):
        code, _, err = self.run_cli(self.write([CLEAN]), "--as-of", "yesterday")
        self.assertEqual(code, 2)
        self.assertIn("unrecognised date", err)

    def test_negative_stale_years_exits_two(self):
        code, _, err = self.run_cli(self.write([CLEAN]), "--stale-years", "-1")
        self.assertEqual(code, 2)
        self.assertIn("cannot be negative", err)

    def test_zero_outlier_factor_exits_two(self):
        code, _, err = self.run_cli(self.write([CLEAN]), "--outlier-factor", "0")
        self.assertEqual(code, 2)
        self.assertIn("above zero", err)

    def test_missing_column_exits_two(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        handle.write("cpt,price\n99213,145\n")
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        code, _, err = self.run_cli(handle.name)
        self.assertEqual(code, 2)
        self.assertIn("missing column", err)


class OutputTests(CliCase):
    def test_json_parses(self):
        code, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-31", "--format", "json")
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out)["totals"]["lines"], 1)

    def test_csv_header(self):
        _, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-31", "--format", "csv")
        self.assertTrue(out.startswith("row,cpt,revenue_code"))

    def test_quiet_prints_nothing(self):
        _, out, _ = self.run_cli(self.write([BAD]), "--as-of", "2026-12-31", "--quiet")
        self.assertEqual(out, "")

    def test_html_written(self):
        target = pathlib.Path(tempfile.mkdtemp()) / "dashboard.html"
        code, out, _ = self.run_cli(self.write([CLEAN]), "--as-of", "2026-12-31", "--html", str(target))
        self.assertEqual(code, 0)
        self.assertIn("<!DOCTYPE html>", target.read_text(encoding="utf-8"))
        self.assertIn("dashboard written to", out)

    def test_html_failure_exits_two(self):
        code, _, err = self.run_cli(self.write([CLEAN]), "--html", "/nope/dir/dash.html")
        self.assertEqual(code, 2)
        self.assertIn("could not write", err)

    def test_list_revenue_codes(self):
        code, out, _ = self.run_cli("--list-revenue-codes")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), len(codes.REVENUE_FAMILIES))

    def test_version_constant_is_semver(self):
        self.assertRegex(__version__, r"^\d+\.\d+\.\d+$")


class ExampleTests(unittest.TestCase):
    def setUp(self):
        self.root = pathlib.Path(__file__).resolve().parent.parent

    def test_example_script_writes_a_file_that_loads(self):
        import subprocess

        script = self.root / "examples" / "make_example.py"
        target = self.root / "examples" / "chargemaster.csv"
        result = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, cwd=str(self.root))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(target.exists())

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main([str(target), "--as-of", "2026-12-31"])
        self.assertEqual(code, 1)
        for phrase in ("different prices", "no price", "negative", "years ago"):
            self.assertIn(phrase, out.getvalue())

    def test_example_covers_every_rule(self):
        sys.path.insert(0, str(self.root / "examples"))
        try:
            import make_example
        finally:
            sys.path.pop(0)
        from chargemastercheck.check import RULE_LABEL

        columns = [name.lower() for name in make_example.COLUMNS]
        rows = [dict(zip(columns, values)) for values in make_example.ROWS]
        report = build_report(rows, as_of=dt.date(2026, 12, 31))
        fired = {rule for rule, _, _ in report.by_rule()}
        self.assertEqual(set(RULE_LABEL) - fired, set())


if __name__ == "__main__":
    unittest.main()

"""Text, JSON, CSV and HTML output."""

from __future__ import annotations

import datetime as dt
import json
import unittest

from chargemastercheck.check import build_report
from chargemastercheck.render import build_html, money, render_csv, render_json, render_text

AS_OF = dt.date(2026, 12, 31)

ROWS = [
    {"cpt": "99213", "description": "Office visit", "revenue_code": "0510", "price": "145.00",
     "effective_date": "2026-01-01", "department": "Clinic", "type": "facility"},
    {"cpt": "71046", "description": "Chest x-ray", "revenue_code": "0320", "price": "85.00",
     "effective_date": "2026-02-01", "department": "Radiology", "type": "facility"},
    {"cpt": "71046", "description": "Chest x-ray", "revenue_code": "0320", "price": "185.00",
     "effective_date": "2026-02-01", "department": "Radiology", "type": "facility"},
    {"cpt": "7104", "description": "Short code", "revenue_code": "0320", "price": "",
     "effective_date": "soon", "department": "Radiology", "type": "facility"},
]


def report():
    return build_report([dict(row) for row in ROWS], as_of=AS_OF)


class FormatTests(unittest.TestCase):
    def test_money(self):
        self.assertEqual(money(1234.5), "$1,234.50")

    def test_money_none(self):
        self.assertEqual(money(None), "n/a")


class TextTests(unittest.TestCase):
    def setUp(self):
        self.text = render_text(report())

    def test_header(self):
        self.assertIn("chargemastercheck", self.text)
        self.assertIn("2026-12-31", self.text)

    def test_totals(self):
        self.assertIn("4 lines", self.text)

    def test_verdict(self):
        self.assertIn("fix the errors first", self.text)

    def test_row_detail(self):
        self.assertIn("row 5", self.text)

    def test_clean_lines_are_not_listed(self):
        clean = render_text(build_report([dict(ROWS[0])], as_of=AS_OF))
        self.assertIn("clean enough to load", clean)
        self.assertIn("1 clean line", clean)

    def test_unreadable_rows(self):
        text = render_text(build_report([{"cpt": "", "revenue_code": "", "price": ""}], as_of=AS_OF))
        self.assertIn("could not be read", text)


class JsonTests(unittest.TestCase):
    def setUp(self):
        self.payload = json.loads(render_json(report()))

    def test_tool_and_version(self):
        self.assertEqual(self.payload["tool"], "chargemastercheck")
        self.assertRegex(self.payload["version"], r"^\d+\.\d+\.\d+$")

    def test_totals(self):
        totals = self.payload["totals"]
        self.assertEqual(totals["lines"], 4)
        self.assertFalse(totals["ready"])

    def test_settings(self):
        self.assertEqual(self.payload["settings"]["stale_years"], 3)

    def test_departments(self):
        names = [entry["department"] for entry in self.payload["departments"]]
        self.assertIn("Radiology", names)

    def test_line_findings(self):
        line = next(l for l in self.payload["lines"] if l["cpt"] == "7104")
        self.assertIn("bad_cpt", [f["rule"] for f in line["findings"]])

    def test_stable(self):
        self.assertEqual(render_json(report()), render_json(report()))


class CsvTests(unittest.TestCase):
    def setUp(self):
        self.rows = [line.split(",") for line in render_csv(report()).splitlines()]

    def test_header(self):
        self.assertEqual(self.rows[0], ["row", "cpt", "revenue_code", "price", "department",
                                        "severity", "rule", "message"])

    def test_one_row_per_finding(self):
        self.assertGreaterEqual(len(self.rows) - 1, 4)


class HtmlTests(unittest.TestCase):
    def setUp(self):
        self.html = build_html(report(), source="chargemaster.csv",
                               generated_at=dt.datetime(2026, 12, 31, 21, 50))

    def test_complete_document(self):
        self.assertTrue(self.html.startswith("<!DOCTYPE html>"))
        self.assertIn("</html>", self.html)

    def test_theme_inlined(self):
        self.assertIn("--accent", self.html)
        self.assertIn(".page{max-width", self.html)

    def test_toggle(self):
        self.assertIn('id="theme-toggle"', self.html)
        self.assertIn("codifyre-chargemastercheck-theme", self.html)

    def test_cards(self):
        for label in ("Lines", "Errors", "Warnings", "Verdict"):
            self.assertIn(f'<div class="k">{label}</div>', self.html)

    def test_departments_section(self):
        self.assertIn("Departments", self.html)
        self.assertIn("Radiology", self.html)

    def test_escaping(self):
        dirty = build_report([{"cpt": "99213", "description": "<script>x</script>",
                               "revenue_code": "0510", "price": "10"}], as_of=AS_OF)
        html = build_html(dirty)
        self.assertNotIn("<script>x</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_empty_report(self):
        self.assertIn("No lines in the file.", build_html(build_report([], as_of=AS_OF)))


if __name__ == "__main__":
    unittest.main()

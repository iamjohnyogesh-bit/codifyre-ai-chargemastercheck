"""Parsing, rules and report totals."""

from __future__ import annotations

import csv
import datetime as dt
import os
import tempfile
import unittest

from chargemastercheck.check import (
    ERROR, WARNING, ChargeError, build_report, parse_date, parse_money, read_rows,
)

AS_OF = dt.date(2026, 12, 31)

CLEAN = {
    "cpt": "99213", "description": "Office visit", "revenue_code": "0510",
    "price": "145.00", "effective_date": "2026-01-01", "department": "Clinic",
    "type": "facility", "note": "",
}


def row(**overrides):
    data = dict(CLEAN)
    data.update(overrides)
    return data


def rules(line):
    return [finding.rule for finding in line.findings]


class ParseTests(unittest.TestCase):
    def test_money_plain(self):
        self.assertEqual(parse_money("145"), 145.0)

    def test_money_symbols(self):
        self.assertEqual(parse_money(" $1,450.50 "), 1450.5)

    def test_money_negative_in_parentheses(self):
        self.assertEqual(parse_money("(12.00)"), -12.0)

    def test_money_blank_raises(self):
        with self.assertRaises(ValueError):
            parse_money("")

    def test_money_junk_raises(self):
        with self.assertRaises(ValueError):
            parse_money("free")

    def test_date_iso(self):
        self.assertEqual(parse_date("2026-12-31"), AS_OF)

    def test_date_us(self):
        self.assertEqual(parse_date("12/31/2026"), AS_OF)

    def test_date_junk_raises(self):
        with self.assertRaises(ValueError):
            parse_date("soon")


class CleanLineTests(unittest.TestCase):
    def build(self, **overrides):
        return build_report([row(**overrides)], as_of=AS_OF).lines[0]

    def test_clean_line_has_no_findings(self):
        line = self.build()
        self.assertEqual(rules(line), [])
        self.assertTrue(line.clean)

    def test_price_is_kept(self):
        self.assertEqual(self.build().price, 145.0)

    def test_label_names_code_and_revenue(self):
        self.assertEqual(self.build().label, "99213 / 0510")

    def test_hcpcs_code_is_accepted(self):
        line = self.build(cpt="J1885", revenue_code="0250", type="drug")
        self.assertEqual(rules(line), [])

    def test_line_type_is_lowercased(self):
        self.assertEqual(self.build(type="Facility").line_type, "facility")


class RuleTests(unittest.TestCase):
    def build(self, **overrides):
        return build_report([row(**overrides)], as_of=AS_OF).lines[0]

    def test_missing_cpt_errors(self):
        self.assertIn("bad_cpt", rules(self.build(cpt="")))

    def test_short_cpt_errors(self):
        self.assertIn("bad_cpt", rules(self.build(cpt="7104")))

    def test_letters_only_cpt_errors(self):
        self.assertIn("bad_cpt", rules(self.build(cpt="ABCDE")))

    def test_missing_revenue_errors(self):
        self.assertIn("bad_revenue", rules(self.build(revenue_code="")))

    def test_three_digit_revenue_errors(self):
        self.assertIn("bad_revenue", rules(self.build(revenue_code="250")))

    def test_unknown_revenue_family_errors(self):
        self.assertIn("bad_revenue", rules(self.build(revenue_code="9998")))

    def test_missing_description_warns(self):
        self.assertIn("missing_description", rules(self.build(description="")))

    def test_missing_price_errors(self):
        self.assertIn("price_missing", rules(self.build(price="")))

    def test_unparseable_price_errors(self):
        self.assertIn("price_missing", rules(self.build(price="free")))

    def test_zero_price_warns(self):
        finding = next(f for f in self.build(price="0").findings if f.rule == "price_zero")
        self.assertEqual(finding.severity, WARNING)

    def test_negative_price_errors(self):
        self.assertIn("price_negative", rules(self.build(price="-5")))

    def test_bad_date_errors(self):
        self.assertIn("bad_date", rules(self.build(effective_date="not a date")))

    def test_future_effective_warns(self):
        self.assertIn("future_effective", rules(self.build(effective_date="2027-06-01")))

    def test_stale_price_warns(self):
        self.assertIn("stale_price", rules(self.build(effective_date="2019-01-01")))

    def test_stale_years_setting_is_honoured(self):
        report = build_report([row(effective_date="2023-01-01")], as_of=AS_OF, stale_years=5)
        self.assertNotIn("stale_price", rules(report.lines[0]))

    def test_recent_date_is_quiet(self):
        self.assertNotIn("stale_price", rules(self.build(effective_date="2025-06-01")))

    def test_unknown_type_warns(self):
        self.assertIn("type_unknown", rules(self.build(type="mystery")))

    def test_blank_type_is_quiet(self):
        self.assertNotIn("type_unknown", rules(self.build(type="")))

    def test_duplicate_cpt_at_two_prices_errors(self):
        rows = [row(price="85"), row(price="185")]
        report = build_report(rows, as_of=AS_OF)
        for line in report.lines:
            self.assertIn("duplicate_cpt", rules(line))

    def test_duplicate_row_same_price_warns(self):
        rows = [row(), row()]
        report = build_report(rows, as_of=AS_OF)
        self.assertEqual(rules(report.lines[0]), [])
        self.assertIn("duplicate_row", rules(report.lines[1]))

    def test_outlier_needs_three_lines_in_the_department(self):
        rows = [row(cpt="99213", price="100"), row(cpt="99214", price="110"), row(cpt="99215", price="900")]
        report = build_report(rows, as_of=AS_OF)
        self.assertIn("outlier_price", rules(report.lines[2]))
        self.assertNotIn("outlier_price", rules(report.lines[0]))

    def test_outlier_factor_is_configurable(self):
        rows = [row(cpt="99213", price="100"), row(cpt="99214", price="110"), row(cpt="99215", price="900")]
        report = build_report(rows, as_of=AS_OF, outlier_factor=20)
        self.assertNotIn("outlier_price", rules(report.lines[2]))

    def test_supply_line_without_a_code_asks_for_one(self):
        line = self.build(cpt="", revenue_code="0272", type="supply")
        self.assertIn("revenue_needs_code", rules(line))


class ReportTests(unittest.TestCase):
    def build(self, rows=None):
        rows = rows or [
            row(),
            row(cpt="7104"),
            row(cpt="99214", price="215"),
        ]
        return build_report(rows, as_of=AS_OF)

    def test_line_count(self):
        self.assertEqual(len(self.build().lines), 3)

    def test_counts(self):
        counts = self.build().counts()
        self.assertEqual(counts[ERROR], 1)
        self.assertEqual(counts[WARNING], 0)

    def test_ready_false_with_errors(self):
        self.assertFalse(self.build().ready())

    def test_clean_lines(self):
        self.assertEqual([line.cpt for line in self.build().clean_lines()], ["99213", "99214"])

    def test_lines_with_error(self):
        self.assertEqual([line.cpt for line in self.build().lines_with(ERROR)], ["7104"])

    def test_total_price(self):
        self.assertEqual(self.build().total_price(), 505.0)

    def test_departments(self):
        departments = self.build().departments()
        self.assertEqual(departments[0][0], "Clinic")
        self.assertEqual(departments[0][1], 3)

    def test_by_rule_is_sorted(self):
        by_rule = self.build().by_rule()
        self.assertEqual(by_rule, sorted(by_rule))

    def test_sorted_lines_worst_first(self):
        self.assertEqual(self.build().sorted_lines()[0].cpt, "7104")

    def test_row_with_nothing_is_a_problem(self):
        report = build_report([{"cpt": "", "revenue_code": "", "price": ""}], as_of=AS_OF)
        self.assertEqual(len(report.problems), 1)

    def test_empty_report_is_ready(self):
        report = build_report([], as_of=AS_OF)
        self.assertTrue(report.ready())
        self.assertEqual(report.total_price(), 0.0)

    def test_row_numbers_start_at_two(self):
        self.assertEqual(self.build().lines[0].row, 2)


class ReadRowsTests(unittest.TestCase):
    def write(self, text):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        handle.write(text)
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        return handle.name

    def test_reads_and_lowercases(self):
        path = self.write("CPT,Revenue_Code,Price\n99213,0510,145\n")
        rows = read_rows(path)
        self.assertEqual(rows[0]["cpt"], "99213")

    def test_blank_rows_skipped(self):
        path = self.write("cpt,revenue_code,price\n99213,0510,145\n,,\n")
        self.assertEqual(len(read_rows(path)), 1)

    def test_missing_column_raises(self):
        path = self.write("cpt,price\n99213,145\n")
        with self.assertRaises(ChargeError) as caught:
            read_rows(path)
        self.assertIn("revenue_code", str(caught.exception))

    def test_empty_file_raises(self):
        with self.assertRaises(ChargeError):
            read_rows(self.write(""))

    def test_bom_is_stripped(self):
        path = self.write("\ufeffcpt,revenue_code,price\n99213,0510,145\n")
        self.assertEqual(read_rows(path)[0]["cpt"], "99213")

    def test_round_trip_with_writer(self):
        handle = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        writer = csv.writer(handle)
        writer.writerow(["cpt", "revenue_code", "price"])
        writer.writerow(["99213", "0510", "145"])
        handle.close()
        self.addCleanup(os.unlink, handle.name)
        self.assertEqual(len(build_report(read_rows(handle.name), as_of=AS_OF).lines), 1)


if __name__ == "__main__":
    unittest.main()

"""Reference tables."""

from __future__ import annotations

import unittest

from chargemastercheck import codes


class RevenueTests(unittest.TestCase):
    def test_table_is_not_empty(self):
        self.assertGreater(len(codes.REVENUE_FAMILIES), 100)

    def test_every_code_is_four_digits(self):
        for code in codes.REVENUE_FAMILIES:
            self.assertEqual(len(code), 4, code)
            self.assertTrue(code.isdigit(), code)

    def test_lookup_ignores_whitespace(self):
        self.assertEqual(codes.revenue_family(" 0450 "), "Emergency room")

    def test_unknown_code_is_none(self):
        self.assertIsNone(codes.revenue_family("9998"))
        self.assertIsNone(codes.revenue_family(""))

    def test_coded_families_need_a_code(self):
        self.assertTrue(codes.needs_a_code("0450"))
        self.assertTrue(codes.needs_a_code("0320"))
        self.assertFalse(codes.needs_a_code("0110"))
        self.assertFalse(codes.needs_a_code(""))

    def test_all_revenue_codes_is_sorted(self):
        listed = codes.all_revenue_codes()
        self.assertEqual(listed, sorted(listed))
        self.assertEqual(len(listed), len(codes.REVENUE_FAMILIES))

    def test_line_types_are_documented(self):
        for name, text in codes.LINE_TYPES.items():
            self.assertTrue(text.strip(), name)
        self.assertIn("facility", codes.LINE_TYPES)


if __name__ == "__main__":
    unittest.main()

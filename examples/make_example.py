"""Write a small chargemaster with one of every problem in it.

    python examples/make_example.py
    python -m chargemastercheck examples/chargemaster.csv --as-of 2026-12-31
"""

from __future__ import annotations

import csv
import pathlib

COLUMNS = ["cpt", "description", "revenue_code", "price", "effective_date", "department", "type", "note"]

# A clean department first, then one line per problem a chargemaster review
# turns up: the same code at two prices, a code with no price, a zero price, a
# negative price, a price nobody has touched in years, a price effective in the
# future, a bad revenue code, a coded family with no code, a price far from its
# department median, a line type nobody recognises, and a duplicated row.
ROWS = [
    ["99213", "Office visit, established, 20 minutes", "0510", "145.00", "2026-01-01", "Clinic", "facility", ""],
    ["99214", "Office visit, established, 30 minutes", "0510", "215.00", "2026-01-01", "Clinic", "facility", ""],
    ["99215", "Office visit, established, 40 minutes", "0510", "295.00", "2026-01-01", "Clinic", "facility", ""],

    ["71046", "Chest x-ray, two views", "0320", "85.00", "2026-02-01", "Radiology", "facility", ""],
    ["71046", "Chest x-ray, two views", "0320", "185.00", "2026-02-01", "Radiology", "facility", "second entry at a different price"],
    ["71047", "Chest x-ray, three views", "0320", "96.00", "2026-02-01", "Radiology", "facility", ""],
    ["71048", "Chest x-ray, four views", "0320", "", "2026-02-01", "Radiology", "facility", "price never filled in"],
    ["71260", "CT chest with contrast", "0322", "1450.00", "2026-03-01", "Radiology", "facility", ""],

    ["80053", "Comprehensive metabolic panel", "0300", "0", "2026-01-15", "Laboratory", "facility", "zero priced"],
    ["85025", "Complete blood count with differential", "0305", "-12.00", "2026-01-15", "Laboratory", "facility", "negative price"],
    ["84443", "Thyroid stimulating hormone", "0301", "38.00", "2019-06-01", "Laboratory", "facility", "last reviewed years ago"],

    ["J1885", "Ketorolac tromethamine 15 mg", "0250", "12.50", "2027-01-01", "Pharmacy", "drug", "effective in the future"],
    ["J1100", "Dexamethasone sodium phosphate 1 mg", "250", "4.20", "2026-01-01", "Pharmacy", "drug", "revenue code has three digits"],
    ["99284", "Emergency department visit, level 4", "0450", "880.00", "2026-04-01", "Emergency", "facility", ""],
    ["99285", "Emergency department visit, level 5", "0450", "1280.00", "2026-04-01", "Emergency", "facility", ""],
    ["12002", "Simple repair, 2.5 cm or less", "0360", "410.00", "2026-04-01", "Emergency", "facility", ""],
    ["12004", "Simple repair, 2.6 to 7.5 cm", "0360", "18500.00", "2026-04-01", "Emergency", "facility", "one too many zeros"],
    ["36415", "Venipuncture", "0300", "8.00", "2026-01-15", "Laboratory", "draw", "line type nobody uses"],
    ["93000", "Electrocardiogram, routine", "0730", "62.00", "2026-01-01", "Cardiology", "facility", ""],
    ["93000", "Electrocardiogram, routine", "0730", "62.00", "2026-01-01", "Cardiology", "facility", "same line entered twice"],

    ["7104", "Chest x-ray, code typed short", "0320", "85.00", "2026-02-01", "Radiology", "facility", "four digit code"],
    ["96365", "", "0260", "310.00", "2026-05-01", "Infusion", "facility", "description left blank"],
    ["36430", "Blood transfusion", "0380", "420.00", "not a date", "Transfusion", "facility", "effective date typed wrong"],
    ["", "Sterile dressing tray", "0272", "18.00", "2026-01-01", "Supply", "supply", "supply line with no code"],
]


def main() -> int:
    target = pathlib.Path(__file__).with_name("chargemaster.csv")
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(ROWS)
    print(f"wrote {target} ({len(ROWS)} lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

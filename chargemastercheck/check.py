"""Read a chargemaster and find the lines that will not survive a claim."""

from __future__ import annotations

import csv
import datetime as dt
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from . import codes

ERROR = "error"
WARNING = "warning"
SEVERITIES = (ERROR, WARNING)

REQUIRED_COLUMNS = ("cpt", "revenue_code", "price")
KNOWN_COLUMNS = (
    "cpt", "description", "revenue_code", "price", "effective_date",
    "department", "type", "note",
)

DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%Y/%m/%d", "%m-%d-%Y")

RULE_LABEL = {
    "bad_cpt": "the CPT or HCPCS code does not look right",
    "bad_revenue": "the revenue code does not parse",
    "revenue_needs_code": "a revenue family that needs a CPT and has none",
    "missing_description": "no description",
    "price_missing": "no price, or a price that will not parse",
    "price_zero": "a price of zero",
    "price_negative": "a negative price",
    "bad_date": "an effective date that will not parse",
    "future_effective": "an effective date in the future",
    "stale_price": "a price that has not been reviewed in years",
    "duplicate_cpt": "the same code twice at different prices",
    "duplicate_row": "the same code and price twice",
    "type_unknown": "a line type this tool does not know",
    "outlier_price": "a price far from the department median",
}


class ChargeError(ValueError):
    """Raised when the chargemaster cannot be read."""


def parse_money(value: str) -> float:
    text = (value or "").strip().replace(",", "").replace("$", "")
    if not text:
        raise ValueError("empty price")
    if text.startswith("(") and text.endswith(")"):
        text = "-" + text[1:-1]
    return float(text)


def parse_date(value: str) -> dt.date:
    text = (value or "").strip()
    if not text:
        raise ValueError("empty date")
    for fmt in DATE_FORMATS:
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date {text!r}, use YYYY-MM-DD")


@dataclass
class Finding:
    severity: str
    rule: str
    message: str

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")

    @property
    def label(self) -> str:
        return RULE_LABEL.get(self.rule, self.rule)


@dataclass
class Line:
    row: int
    cpt: str = ""
    description: str = ""
    revenue_code: str = ""
    price: Optional[float] = None
    effective_date: Optional[dt.date] = None
    department: str = ""
    line_type: str = ""
    note: str = ""
    findings: List[Finding] = field(default_factory=list)

    @property
    def label(self) -> str:
        return f"{self.cpt or 'no cpt'} / {self.revenue_code or 'no revenue'}"

    @property
    def errors(self) -> List[Finding]:
        return [finding for finding in self.findings if finding.severity == ERROR]

    @property
    def warnings(self) -> List[Finding]:
        return [finding for finding in self.findings if finding.severity == WARNING]

    @property
    def clean(self) -> bool:
        return not self.findings


@dataclass
class Report:
    as_of: dt.date
    stale_years: int = 3
    outlier_factor: float = 4.0
    lines: List[Line] = field(default_factory=list)
    problems: List[str] = field(default_factory=list)

    def counts(self) -> Dict[str, int]:
        counts = {severity: 0 for severity in SEVERITIES}
        for line in self.lines:
            for finding in line.findings:
                counts[finding.severity] += 1
        return counts

    def by_rule(self) -> List[Tuple[str, str, int]]:
        tally: Counter = Counter()
        severity_of: Dict[str, str] = {}
        for line in self.lines:
            for finding in line.findings:
                tally[finding.rule] += 1
                severity_of[finding.rule] = finding.severity
        return sorted((rule, severity_of[rule], count) for rule, count in tally.items())

    def clean_lines(self) -> List[Line]:
        return [line for line in self.lines if line.clean]

    def lines_with(self, severity: str) -> List[Line]:
        return [line for line in self.lines if any(f.severity == severity for f in line.findings)]

    def ready(self) -> bool:
        return not any(line.errors for line in self.lines)

    def total_price(self) -> float:
        return round(sum(line.price for line in self.lines if line.price is not None), 2)

    def priced_lines(self) -> List[Line]:
        return [line for line in self.lines if line.price is not None]

    def departments(self) -> List[Tuple[str, int, float, float]]:
        """Department, line count, median price, highest price."""
        grouped: Dict[str, List[float]] = defaultdict(list)
        for line in self.priced_lines():
            grouped[line.department or "(none)"].append(line.price)
        rows = []
        for name, prices in grouped.items():
            rows.append((name, len(prices), round(statistics.median(prices), 2), round(max(prices), 2)))
        return sorted(rows, key=lambda row: (-row[1], row[0]))

    def sorted_lines(self) -> List[Line]:
        return sorted(self.lines, key=lambda line: (-len(line.errors), -len(line.warnings), line.row))


def build_line(row: Dict[str, str], index: int, report: Report) -> Line:
    line = Line(row=index)
    findings = line.findings

    line.cpt = (row.get("cpt") or "").strip().upper()
    line.description = (row.get("description") or "").strip()
    line.revenue_code = (row.get("revenue_code") or "").strip()
    line.department = (row.get("department") or "").strip()
    line.line_type = (row.get("type") or "").strip().lower()
    line.note = (row.get("note") or "").strip()

    if not line.cpt:
        findings.append(Finding(ERROR, "bad_cpt", "no CPT or HCPCS code"))
    elif not (len(line.cpt) == 5 and line.cpt.isalnum()):
        findings.append(Finding(ERROR, "bad_cpt", f"code {line.cpt!r} is not five letters or digits"))
    elif line.cpt[0].isalpha() and line.cpt[1:4].isdigit() and line.cpt[4].isdigit():
        pass  # a well formed HCPCS level II code
    elif line.cpt.isalpha():
        findings.append(Finding(ERROR, "bad_cpt", f"code {line.cpt!r} is letters only"))

    if not line.revenue_code:
        findings.append(Finding(ERROR, "bad_revenue", "no revenue code"))
    elif not (len(line.revenue_code) == 4 and line.revenue_code.isdigit()):
        findings.append(Finding(ERROR, "bad_revenue", f"revenue code {line.revenue_code!r} is not four digits"))
    elif codes.revenue_family(line.revenue_code) is None:
        findings.append(Finding(ERROR, "bad_revenue", f"revenue code {line.revenue_code} is not in a known family"))
    elif codes.needs_a_code(line.revenue_code) and not line.cpt:
        findings.append(Finding(WARNING, "revenue_needs_code",
                                f"revenue {line.revenue_code} normally carries a CPT or HCPCS"))

    if not line.description:
        findings.append(Finding(WARNING, "missing_description", "no description on the line"))

    price_raw = (row.get("price") or "").strip()
    if not price_raw:
        findings.append(Finding(ERROR, "price_missing", "no price"))
    else:
        try:
            line.price = parse_money(price_raw)
        except ValueError:
            findings.append(Finding(ERROR, "price_missing", f"price {price_raw!r} is not a number"))
    if line.price is not None:
        if line.price == 0:
            findings.append(Finding(WARNING, "price_zero", "the price is zero"))
        elif line.price < 0:
            findings.append(Finding(ERROR, "price_negative", f"the price is negative ({line.price:,.2f})"))

    date_raw = (row.get("effective_date") or "").strip()
    if date_raw:
        try:
            line.effective_date = parse_date(date_raw)
        except ValueError:
            findings.append(Finding(ERROR, "bad_date", f"effective date {date_raw!r} is not a date"))
        else:
            if line.effective_date > report.as_of:
                findings.append(Finding(WARNING, "future_effective",
                                        f"effective {line.effective_date.isoformat()}, after {report.as_of.isoformat()}"))
            elif line.effective_date < _years_before(report.as_of, report.stale_years):
                findings.append(Finding(
                    WARNING, "stale_price",
                    f"last effective {line.effective_date.isoformat()}, more than {report.stale_years} years ago",
                ))

    if line.line_type and line.line_type not in codes.LINE_TYPES:
        findings.append(Finding(WARNING, "type_unknown", f"line type {line.line_type!r} is not one of "
                                                         f"{', '.join(sorted(codes.LINE_TYPES))}"))
    return line


def _years_before(day: dt.date, years: int) -> dt.date:
    try:
        return day.replace(year=day.year - years)
    except ValueError:
        return day.replace(year=day.year - years, day=28)


def _duplicates(report: Report) -> None:
    by_code: Dict[str, List[Line]] = defaultdict(list)
    for line in report.lines:
        if line.cpt:
            by_code[line.cpt].append(line)
    for code, lines in by_code.items():
        if len(lines) < 2:
            continue
        prices = {line.price for line in lines if line.price is not None}
        if len(prices) > 1:
            listing = ", ".join(f"{price:,.2f}" for price in sorted(prices))
            for line in lines:
                line.findings.append(Finding(
                    ERROR, "duplicate_cpt",
                    f"{code} appears {len(lines)} times at different prices ({listing})",
                ))
        else:
            for line in lines[1:]:
                line.findings.append(Finding(
                    WARNING, "duplicate_row", f"{code} at the same price appears more than once",
                ))


def _outliers(report: Report) -> None:
    grouped: Dict[str, List[float]] = defaultdict(list)
    for line in report.priced_lines():
        grouped[line.department or "(none)"].append(line.price)
    medians = {name: statistics.median(prices) for name, prices in grouped.items() if len(prices) >= 3}
    for line in report.priced_lines():
        median = medians.get(line.department or "(none)")
        if median is None or median <= 0:
            continue
        if line.price > median * report.outlier_factor:
            line.findings.append(Finding(
                WARNING, "outlier_price",
                f"{line.price:,.2f} is more than {report.outlier_factor:g} times the "
                f"{line.department or 'department'} median of {median:,.2f}",
            ))


def read_rows(path: str) -> List[Dict[str, str]]:
    with open(path, "r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ChargeError(f"{path} is empty")
        names = [name.strip().lower() for name in reader.fieldnames]
        missing = [name for name in REQUIRED_COLUMNS if name not in names]
        if missing:
            raise ChargeError(
                f"{path} is missing column(s): {', '.join(missing)}. "
                f"Needed at least: {', '.join(REQUIRED_COLUMNS)}. Useful: {', '.join(KNOWN_COLUMNS)}"
            )
        rows = []
        for raw in reader:
            row = {}
            for key, value in raw.items():
                if isinstance(value, list):
                    value = " ".join(part for part in value if part)
                row[(key or "").strip().lower()] = value or ""
            if not any(value.strip() for value in row.values()):
                continue
            rows.append(row)
        return rows


def build_report(
    rows: Sequence[Dict[str, str]],
    as_of: Optional[dt.date] = None,
    stale_years: int = 3,
    outlier_factor: float = 4.0,
) -> Report:
    report = Report(as_of=as_of or dt.date.today(), stale_years=stale_years, outlier_factor=outlier_factor)
    for index, row in enumerate(rows, start=2):
        if not any((row.get(column) or "").strip() for column in ("cpt", "revenue_code", "price")):
            report.problems.append(f"row {index}: no code, revenue code or price")
            continue
        report.lines.append(build_line(row, index, report))
    _duplicates(report)
    _outliers(report)
    return report

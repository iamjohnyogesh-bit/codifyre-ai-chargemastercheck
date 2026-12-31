# chargemastercheck

A second pair of eyes on the chargemaster, before its prices reach a claim.

The chargemaster is the hospital's own price list: a code, a revenue code, a description, a price and an effective date for every billable thing. One line with two prices, a zero price nobody noticed, a revenue code that does not exist, or a price effective next year turns into a rejected claim or a refund months later. `chargemastercheck` reads a plain CSV export, applies the review rules, and names the row.

Built by [Codifyre AI](https://codifyre.ai).

## Quickstart

```bash
git clone https://github.com/iamjohnyogesh-bit/codifyre-ai-chargemastercheck.git
cd codifyre-ai-chargemastercheck
python -m pip install -e .

# a small chargemaster with one of every problem in it
python examples/make_example.py

python -m chargemastercheck examples/chargemaster.csv --as-of 2026-12-31
```

Real output on the generated example file, first lines:

```
chargemastercheck 1.0.0  as of 2026-12-31
24 lines, 23 priced, $24,548.70 on the file
8 errors, 10 warnings, 8 clean lines
verdict: fix the errors first

row 25  -  revenue 0272  $18.00  Supply
  Sterile dressing tray
  error   the CPT or HCPCS code does not look right: no CPT or HCPCS code
  warning a revenue family that needs a CPT and has none: revenue 0272 normally carries a CPT or HCPCS

row 5  71046  revenue 0320  $85.00  Radiology
  Chest x-ray, two views
  error   the same code twice at different prices: 71046 appears 2 times at different prices (85.00, 185.00)

row 6  71046  revenue 0320  $185.00  Radiology
  Chest x-ray, two views
  error   the same code twice at different prices: 71046 appears 2 times at different prices (85.00, 185.00)

row 8  71048  revenue 0320  n/a  Radiology
  Chest x-ray, four views
```

Exit codes: `0` no errors, `1` findings at or above `--fail-on`, `2` the file could not be read.

## Input format

One row per chargemaster line.

| column | needed | example | notes |
| --- | --- | --- | --- |
| `cpt` | yes | `99213` | CPT or HCPCS level II, five characters |
| `revenue_code` | yes | `0510` | four digits |
| `price` | yes | `145.00` | `$1,450.50` and `(12.00)` are read |
| `description` | no | `Office visit` | shown in the output |
| `effective_date` | no | `2026-01-01` | `YYYY-MM-DD`, `MM/DD/YYYY`, `MM-DD-YYYY` |
| `department` | no | `Radiology` | used for the price-outlier check |
| `type` | no | `facility` | facility, professional, supply or drug |
| `note` | no | `reviewed by pharmacy` | carried through to the output |

## What it checks

| rule | severity | what it catches |
| --- | --- | --- |
| `bad_cpt` | error | missing, not five characters, or letters only |
| `bad_revenue` | error | missing, not four digits, or not a known revenue family |
| `revenue_needs_code` | warning | a revenue family that normally carries a CPT with none on the line |
| `missing_description` | warning | no description |
| `price_missing` | error | no price, or a price that will not parse |
| `price_zero` | warning | a price of zero |
| `price_negative` | error | a negative price |
| `bad_date` | error | an effective date that will not parse |
| `future_effective` | warning | an effective date after `--as-of` |
| `stale_price` | warning | a price older than `--stale-years` (default 3) |
| `duplicate_cpt` | error | the same code twice at different prices |
| `duplicate_row` | warning | the same code at the same price twice |
| `type_unknown` | warning | a line type this tool does not know |
| `outlier_price` | warning | a price more than `--outlier-factor` (default 4) times its department median |

The outlier check needs at least three priced lines in a department before it says anything, so a small export does not produce noise.

## Other output

```bash
# machine readable
python -m chargemastercheck chargemaster.csv --format json > review.json
python -m chargemastercheck chargemaster.csv --format csv  > review.csv

# a dashboard you can open or attach to an email
python -m chargemastercheck chargemaster.csv --html dashboard.html

# use it as a gate: fail on warnings too, print nothing on success
python -m chargemastercheck chargemaster.csv --fail-on warning --quiet

# review the revenue code table it uses
python -m chargemastercheck --list-revenue-codes
```

The dashboard is one self-contained file, light by default with a dark toggle, and no network calls except the font.

## What it does not do

- It does not set prices. It flags the lines that look wrong, not the ones priced above cost or below contract.
- It does not know your payer contracts or fee schedules. A price can be internally consistent and still be a losing rate.
- It does not check coding rules. A CPT that is valid but wrong for the service is a coding review, not a chargemaster review.
- The revenue code table is the standard list, not every payer's local variation.

## Tests

```bash
python -m unittest discover -s tests -t .
```

107 tests, standard library only, no network.

## License

MIT, Copyright (c) 2026 Yogesh Ramasubbu. See [LICENSE](LICENSE).

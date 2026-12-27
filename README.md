<p align="center">
  <img src="assets/banner.svg" alt="Personal Budget Manager banner" width="100%" />
</p>

![built with: Python and pandas](https://img.shields.io/badge/built%20with-Python%20and%20pandas-F97316?style=flat&labelColor=FFF3E6&color=F97316)

# Personal Budget Manager

Command-line app to record personal income and expenses (**Release 1**) and to analyse them
with **pandas** (**Release 2**): data-quality checks, per-currency summaries, a category
ranking with percentages, filters and CSV exports.

**Submitted version:** commit `<fill in after the final push>`

## Setup

Python 3.10 or newer. From the `budget-manager` folder:

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt    # pandas==3.1.2
```

All commands below are run from the `budget-manager` folder with the virtual environment
activated. `PYTHONPATH=src` tells Python where the `budget_manager` package is
(Windows PowerShell: `$env:PYTHONPATH="src"`, then `python -m budget_manager.cli ...`).

## Release 2: analysis with pandas

### Analyse a file

```bash
PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse
```

It prints a data-quality report (valid / invalid rows with the reason for each invalid row),
then an overview, a monthly summary and an expense ranking with percentages, **all per currency**.

### Filter transactions (year-month and/or category)

```bash
PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse --month 2026-10
PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse --category food
PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse --month 2026-10 --category food
```

### Export the reports

```bash
PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv export --out-dir results
PYTHONPATH=src python -m budget_manager.cli --file data/sample_invalid.csv export --out-dir results/invalid_sample
```

Each export writes three files (filters `--month` / `--category` can also be used):

| File | Columns |
|---|---|
| `monthly_summary.csv` | currency, month, transactions, income, expenses, balance |
| `category_ranking.csv` | currency, category, total_expenses, currency_total_expenses, share_pct |
| `invalid_rows.csv` | row, id, date, kind, category, amount, currency, reason |

The exported examples are in [`results/`](results/) and [`results/invalid_sample/`](results/invalid_sample/).
The original transaction file is only read, never modified, and `export` refuses to write a
report over the input file.

### Example output

```
$ PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse
File: data/sample_valid.csv
Data quality: 22 valid rows, 0 invalid rows

== Overview (per currency) ==
currency  transactions  total_income  total_expenses  balance
     EUR            18       6200.00         3440.00  2760.00
     USD             4        500.00          300.00   200.00

== Monthly summary (per currency) ==
currency   month  transactions  income  expenses  balance
     EUR 2026-09             6 2000.00   1100.00   900.00
     EUR 2026-10             7 2200.00   1140.00  1060.00
     EUR 2026-11             5 2000.00   1200.00   800.00
     USD 2026-10             2  500.00    150.00   350.00
     USD 2026-11             2    0.00    150.00  -150.00

== Expense ranking by category (per currency) ==
currency  category  total_expenses  currency_total_expenses  share_pct
     EUR   housing         2400.00                  3440.00      69.77
     EUR      food          480.00                  3440.00      13.95
     EUR   leisure          370.00                  3440.00      10.76
     EUR transport          140.00                  3440.00       4.07
     EUR    health           50.00                  3440.00       1.45
     USD   leisure          150.00                   300.00      50.00
     USD transport          100.00                   300.00      33.33
     USD      food           50.00                   300.00      16.67
share_pct = total_expenses / currency_total_expenses * 100 (denominator: total expenses of the same currency; N/A when it is 0)
```

```
$ PYTHONPATH=src python -m budget_manager.cli --file data/sample_invalid.csv analyse
File: data/sample_invalid.csv
Data quality: 3 valid rows, 12 invalid rows
  Row 4 (id 'T102'): duplicate id 'T102' (only its first row is kept)
  Row 5 (id 'T103'): date must be a real date in format YYYY-MM-DD (got '2026-13-45')
  Row 6 (id 'T104'): amount must be a number (got 'abc')
  Row 7 (id 'T105'): amount must be > 0 (got '-5')
  Row 8 (id 'T106'): amount must be > 0 (got '0')
  Row 9 (id 'T107'): amount must be a finite number (got 'inf')
  Row 10 (id 'T108'): kind must be one of expense, income (got 'gift')
  Row 11 (id 'T109'): category must be one of food, transport, housing, leisure, health, salary, other (got 'unicorns')
  Row 12 (id 'T110'): currency must be one of EUR, USD (got 'GBP')
  Row 13 (id 'abc'): id must be 'T' followed by 3 digits (got 'abc')
  Row 14 (id 'T111'): date is missing
  Row 15 (id 'T112'): date must be a real date in format YYYY-MM-DD (got '05/09/2026')
...
```

Filter with only income (boundary case: total expenses are 0, so the percentage is N/A):

```
$ PYTHONPATH=src python -m budget_manager.cli --file data/sample_valid.csv analyse --category salary
...
== Expense ranking by category (per currency) ==
currency      category  total_expenses  currency_total_expenses  share_pct
     EUR (no expenses)            0.00                     0.00        N/A
```

### Error messages (exit code 1)

| Situation | Message |
|---|---|
| File does not exist | `Error: File not found: nope.csv` |
| File of 0 bytes | `Error: File is empty (no header and no rows): ...` |
| Header but no rows | `Error: Dataset is empty: the file has a header but no transactions` |
| Missing columns | `Error: Missing columns: date, kind, category, currency. The file must have these columns: ...` |
| Wrong filter | `Error: month must be in format YYYY-MM, e.g. 2026-10 (got '10-2026')` |
| No valid rows | `No valid transactions to analyse.` |

### Validation rules

| Column | Rule |
|---|---|
| id | `T` followed by 3 digits (e.g. `T001`). **Duplicates:** the first row with an id is kept; every later row with the same id is invalid ("only its first row is kept"). |
| date | A real date in format `YYYY-MM-DD` (`2026-13-45` and `05/09/2026` are invalid) |
| kind | `expense` or `income` |
| category | `food`, `transport`, `housing`, `leisure`, `health`, `salary`, `other` |
| amount | A number, finite (`inf`/`nan` are invalid) and greater than 0 |
| currency | `EUR` or `USD`. Totals and percentages are always calculated separately per currency. |

Every cell is required. Cleaning is limited to unambiguous changes: surrounding spaces are
removed, `kind`/`category` are lower-cased and `currency` is upper-cased. Dates and amounts
are never guessed: if they are wrong, the row is reported as invalid.

### How the analysis works

- **Invalid rows:** the CSV is read as text. A `reason` column starts empty; each rule builds a
  True/False mask and adds its message to the rows that break it. Rows whose `reason` is still
  empty are valid; the others are listed with the file row number.
- **Monthly grouping:** `month` is the first 7 characters of the date (`2026-10-06` → `2026-10`).
  The valid rows are grouped by `currency` and `month`, and income and expenses are summed
  inside each group.
- **Category percentage:** expenses are grouped by `currency` and `category`.
  `share_pct = total_expenses / currency_total_expenses * 100`, where the denominator is the
  total expenses **of the same currency**. If a currency has no expenses, the share is `N/A`.

### Interpretation of the sample data (`data/sample_valid.csv`)

1. **Housing dominates spending:** in EUR, housing is 2,400 of 3,440 total expenses, i.e.
   **69.77 %**. The next category, food, is only 13.95 %.
2. **November had the lowest EUR balance:** 800 EUR, compared with 900 in September and
   1,060 in October. Expenses rose to 1,200 EUR, mainly because leisure went from 60
   (September) to 210 (November); October was the best month because of an extra 200 EUR income.

**Limitation:** the data are synthetic and small (22 transactions over 3 months; only 4 in
USD), so they show how the tool works rather than real spending habits. EUR and USD cannot be
compared or combined because no exchange rate is used.

## Release 1: record transactions

```bash
PYTHONPATH=src python -m budget_manager.cli add expense food 18.50
PYTHONPATH=src python -m budget_manager.cli add income salary 1200 --date 2026-09-01
PYTHONPATH=src python -m budget_manager.cli add expense food 20 --currency USD
PYTHONPATH=src python -m budget_manager.cli list
PYTHONPATH=src python -m budget_manager.cli report
PYTHONPATH=src python -m budget_manager.cli --help
```

Data is saved in `data/transactions.csv` (created automatically; not committed). Use `--file`
to choose another file, e.g. `--file data/sample_transactions.csv` (Release 1 sample with
valid and invalid rows). `report` shows one block per currency.

```
$ PYTHONPATH=src python -m budget_manager.cli add expense food inf
Error: amount must be a finite number (got 'inf')
```

## Tests

```bash
PYTHONPATH=src python tests/test_analysis.py   # Release 2: All 13 analysis tests passed
PYTHONPATH=src python tests/test_budget.py     # Release 1: All 13 tests passed
```

`tests/test_analysis.py` checks, with expected values calculated by hand from the sample files:
a normal summary (EUR 6200 / 3440 / 2760, USD separate), the monthly summary, the ranking and
percentages, a filter (October + food = only T009, 150 EUR), a wrong month, two boundary
cases (only income → N/A; header-only file → "Dataset is empty"), the invalid sample (rows,
reasons and the duplicate rule), missing columns, a missing file, an export/read-back check
(same columns and values, original file unchanged) and the refusal to overwrite the input.
Temporary test files go to `tests/tmp/` (ignored by git).

## Known limitations

- Only EUR and USD are accepted; there is no currency conversion, so totals are never combined.
- Release 1 has no edit, delete or undo command.
- If the data file has invalid rows, Release 1 `add` is blocked until the file is fixed, so that
  bad rows are never deleted silently when the file is saved again.
- Categories and currencies are fixed lists in `validation.py`; new ones need a code change.
- Extra columns in the CSV are ignored by the analysis.
- If the first row with an id is invalid for another reason, a later row with the same id is
  still reported as a duplicate (the id belongs to its first appearance).

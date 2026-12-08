# Design rationale

## Cleaning decision: fix only what is unambiguous, report everything else

When the analysis reads a CSV, it only makes changes that cannot alter the meaning of a value:
surrounding spaces are removed, `kind` and `category` are lower-cased and `currency` is
upper-cased (`" Food "` and `"food"` are clearly the same category). Anything that would need a
guess is never corrected: an impossible date (`2026-13-45`), a date in another format
(`05/09/2026`), a non-numeric, non-finite or non-positive amount, or an unknown currency is
reported as an invalid row with its file row number and the reason. For duplicate ids, the
first row keeps the id and later rows are reported as invalid, because the program cannot know
which copy is correct and must not silently merge or delete records. The original file is
never modified: invalid rows are listed (and exported to `invalid_rows.csv`) so the user can
fix the source themselves.

## Architectural choice: a separate analysis layer that reuses the same rules

The pandas code lives in its own module, `analysis.py`, which only receives and returns
DataFrames (no `print`, no `input`). `cli.py` only parses commands and prints or exports what
`analysis.py` returns, as in Release 1, where `services.py` and `storage.py` hold the logic.
The allowed kinds, categories and currencies, and the schema columns, are imported from
`validation.py` and `models.py`, so Release 1 (adding one transaction) and Release 2
(analysing a whole file) apply exactly the same rules. This makes the analysis testable
without the terminal (`tests/test_analysis.py` calls the functions directly) and means a rule
changes in one place only. Release 1 keeps its own protection: if the data file has invalid
rows, `add` is blocked, because saving would otherwise drop those rows without warning.

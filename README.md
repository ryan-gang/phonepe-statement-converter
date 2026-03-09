# PhonePe Statement Converter

Convert copied PhonePe statement text into structured output files.

## What It Does

For each input text file, the script creates:

1. `<name>.psv` with pipe-separated transaction rows.
2. `<name>.ledger` with basic ledger entries for selected DEBIT rows.

## Input Format

1. Download your PhonePe statement PDF.
2. Copy all text from the PDF.
3. Paste into one or more `.txt` files.

## Usage

```bash
python main.py *.txt
```

## Output Columns (`.psv`)

`ts|payee|txn_id|utr_no|metadata|payer|kind|currency|amount`

## Notes

- The cleaner removes common noise lines such as page headers.
- Null characters (`\x00`) and currency symbol (`₹`) are removed.
- Numeric commas are normalized (example: `31,000` -> `31000`).
- Records are collected in memory before files are written.

## Attribution

The original version of this script was taken from this gist:
https://gist.github.com/vsbabu/37275c9e45b8a496ed987e801950991a

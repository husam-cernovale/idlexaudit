# idlexaudit

Check that identifiers survived a CSV export. Match records by a stable reference, compare only the declared fields as text, and locate differences without printing customer identifiers.

A product catalog can keep the same row count and still lose leading zeros from SKUs. Use an independent stable reference such as an internal row token preserved by both systems. If you only have the SKU itself, this tool cannot reliably pair changed records.

## Two-minute walkthrough

Run from this folder with Python 3.10+ and no external runtime dependencies.

    python3 idlexaudit.py before.csv before.csv --key ref --protect sku --protect serial
    python3 idlexaudit.py before.csv after.csv --key ref --protect sku --protect serial
    python3 -m unittest -v

The first command succeeds. The second intentionally exits 1. The synthetic export reorders rows and columns. The record at position 2 in the original appears at 3 in the export. Its first protected field lost zeros and the second changed after the first 15 digits. Another value became scientific notation and a fourth became a shorter prefix. Inspect originals locally, verify the intended export settings and re-export from a trusted source. No automatic repair is attempted.

## Reading results

| Exit | Meaning |
|---|---|
| 0 | Identical key sets and protected text |
| 1 | Key membership or protected text changed |
| 2 | Incomplete audit, invalid arguments or invalid input. Check stderr |

Success and drift both produce one JSON object. counts aggregates missing or added keys per row and changed fields per cell. examples lists at most 20 findings in original order followed by additions. before and after are logical record positions starting with header 1. field is the one-based order of --protect arguments. Null means inapplicable. A changed key becomes a missing and an added row. Specify --key exactly once. Composite keys are unsupported. Duplicate or whitespace-only keys stop comparison.

Patterns describe shapes, never causes. An empty destination is cleared, an empty origin filled. A new exponent-shaped string gets scientific_form. ASCII digit strings can show leading_zeros_removed or long_digit_suffix_changed (same length above 15 and same initial 15 digits). An exact shorter prefix gets shortened_prefix. Everything else gets changed. Only the first matching label applies. Equivalent numeric values can differ lexically. An exponent-looking code may be intentional.

## Boundaries

UTF-8 with optional BOM, comma separator, double quotes, one header, exact unique nonblank names and rectangular rows. Whitespace, case and Unicode normalization matter. CSV quoting is decoded. The standard parser's strict mode and field limits apply. Two valid header-only files can pass. Unprotected fields and presentation formats are outside scope. No XLSX parsing, formulas, spreadsheet execution, network calls, telemetry or input writes.

For a catalog with multiline descriptions, use logical record numbers to locate the affected entry in a CSV reader. Physical text line numbers may differ. A 1,000-row synthetic catalog is covered by tests. This does not establish a safe file-size limit.

Use bounded trusted local files. Both tables' keys and protected values reside in memory. No hard memory or runtime cap. The report omits keys, cell contents, header names and paths, but counts, positions and patterns remain potentially sensitive. Shell history, process arguments, crashes and hosts are outside this boundary. Never attach real exports to bug reports. Use synthetic reproductions. No compliance or anonymization guarantee.

## Install from source

Version **0.1.0rc4** requires exactly one `--key`. [RC3](https://github.com/husam-cernovale/idlexaudit/tree/342a398566523eabc7e7eeddb922e75944332a49) silently used the last key when given several. Remove any overrides in scripts. Repeating the same or different keys now exits 2 without a JSON report. Repeat `--protect` for distinct fields as before. The optional per-file limits from RC3 are unchanged.

Extract the source archive or use a checkout with version `0.1.0rc4` in `pyproject.toml`. From the directory containing that file, run the following on Linux with Python 3.12.

    python3 -m venv .venv
    .venv/bin/python -m pip install --no-deps .
    .venv/bin/idlexaudit before.csv before.csv --key ref --protect sku
    .venv/bin/idlexaudit before.csv after.csv --key ref --protect sku --protect serial

Expect exit 0 followed by exit 1. The build may download setuptools >=77. The CLI itself runs offline. Package metadata blocks public index upload.

Python 3.10+ is declared. Local verification covers Linux CPython 3.12 only. Other platforms and versions remain unverified.

MIT, see LICENSE. OpenAI Codex assisted with design, implementation, synthetic examples, tests and documentation.

## Optional input limits

    python3 idlexaudit.py before.csv after.csv --key ref --protect sku --max-bytes 1048576 --max-records 10000

Each positive ASCII decimal limit applies separately to each file. Both are optional.
Exact limits pass. Byte counts include the header, BOM and line endings. Regular
files get a size check on opening. Reads allow one extra byte to detect overflow.
Records exclude the header and count quoted multiline fields as part of one row.
The parser reads the first excess row before rejecting it. This is not a memory sandbox. An invalid limit
or excess input returns 2 without a comparison report.

Choose limits for your own exports. Both key tables remain in memory and one
wide row may allocate substantial memory. CSV field limits still apply.
Use trusted local files and separate process limits for memory and time.

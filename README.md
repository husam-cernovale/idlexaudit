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

Success and drift both produce one JSON object. counts aggregates missing or added keys per row and changed fields per cell. examples lists at most 20 findings in original order followed by additions. before and after are logical record positions starting with header 1. field is the one-based order of --protect arguments. Null means inapplicable. A changed key becomes a missing and an added row. Duplicate or whitespace-only keys stop comparison.

Patterns describe shapes, never causes. An empty destination is cleared, an empty origin filled. A new exponent-shaped string gets scientific_form. ASCII digit strings can show leading_zeros_removed or long_digit_suffix_changed (same length above 15 and same initial 15 digits). An exact shorter prefix gets shortened_prefix. Everything else gets changed. Only the first matching label applies. Equivalent numeric values can differ lexically. An exponent-looking code may be intentional.

## Boundaries

UTF-8 with optional BOM, comma separator, double quotes, one header, exact unique nonblank names and rectangular rows. Whitespace, case and Unicode normalization matter. CSV quoting is decoded. The standard parser's strict mode and field limits apply. Two valid header-only files can pass. Unprotected fields and presentation formats are outside scope. No XLSX parsing, formulas, spreadsheet execution, network calls, telemetry or input writes.

Use bounded trusted local files. Both tables' keys and protected values reside in memory. No hard memory or runtime cap. The report omits keys, cell contents, header names and paths, but counts, positions and patterns remain potentially sensitive. Shell history, process arguments, crashes and hosts are outside this boundary. Never attach real exports to bug reports. Use synthetic reproductions. No compliance or anonymization guarantee.

## Installation

For a reviewed local wheel, in a fresh virtual environment run

    python -m pip install --no-index --no-deps ../idlexaudit-0.1.0rc1-py3-none-any.whl

Replace the path with the actual wheel filename. Then replace python3 idlexaudit.py in the examples with idlexaudit. Source builds use setuptools >=77. Tested on Linux Python 3.12 only.

MIT, see LICENSE. OpenAI Codex assisted with design, implementation, synthetic examples, tests and documentation. This private candidate has no claimed production adoption.

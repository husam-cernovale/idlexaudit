"""Compare protected CSV text fields using an independent stable key."""
import argparse
import csv
import io
import json
import os
import stat
import re
import sys
from collections import Counter


class Invalid(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "Invalid arguments. Run idlexaudit --help\n")


def positive(value):
    if not re.fullmatch(r"[0-9]+", value) or int(value) < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return int(value)


class LimitedInput(io.RawIOBase):
    """Count actual bytes too, in case the file grows after opening."""

    def __init__(self, raw, limit, side):
        self.raw = raw
        self.remaining = limit
        self.side = side

    def close(self):
        self.raw.close()
        super().close()

    def readable(self):
        return True

    def readinto(self, buf):
        n = self.raw.readinto(memoryview(buf)[:self.remaining + 1])
        if n > self.remaining:
            raise Invalid(f"{self.side}: byte limit exceeded")
        self.remaining -= n
        return n


def open_csv(path, limit, side):
    if limit is None:
        return open(path, encoding="utf-8-sig", newline="")
    raw = open(path, "rb", buffering=0)
    try:
        info = os.fstat(raw.fileno())
        if stat.S_ISREG(info.st_mode) and info.st_size > limit:
            raise Invalid(f"{side}: byte limit exceeded")
        return io.TextIOWrapper(io.BufferedReader(LimitedInput(raw, limit, side)),
                                encoding="utf-8-sig", newline="")
    except BaseException:
        raw.close()
        raise


def read_table(path, fields, side, max_bytes=None, max_records=None):
    rows = {}
    number = 1
    try:
        with open_csv(path, max_bytes, side) as stream:
            records = csv.reader(stream, strict=True)
            names = next(records, [])
            if not names or any(not x.strip() for x in names) or len(set(names)) != len(names):
                raise Invalid(f"{side}: invalid header")
            if not set(fields).issubset(names):
                raise Invalid(f"{side}: required column absent")
            indices = [names.index(name) for name in fields]
            for number, row in enumerate(records, 2):
                if max_records is not None and number - 1 > max_records:
                    raise Invalid(f"{side}: record limit exceeded")
                if len(row) != len(names):
                    raise Invalid(f"{side}: wrong width at record {number}")
                key = row[indices[0]]
                if not key.strip():
                    raise Invalid(f"{side}: blank key at record {number}")
                if key in rows:
                    raise Invalid(f"{side}: duplicate key at records {rows[key][0]} and {number}")
                rows[key] = number, tuple(row[i] for i in indices[1:])
    except (OSError, ValueError, csv.Error):
        raise Invalid(f"{side}: cannot read UTF-8 CSV") from None
    return rows


def pattern(old, new):
    if not new:
        return "cleared"
    if not old:
        return "filled"
    if re.fullmatch(r"[+-]?(?:[0-9]+(?:[.][0-9]*)?|[.][0-9]+)[eE][+-]?[0-9]+", new):
        return "scientific_form"
    if old.isascii() and old.isdigit() and new.isascii() and new.isdigit():
        if len(new) < len(old) and old.endswith(new) and not old[:-len(new)].strip("0"):
            return "leading_zeros_removed"
        if len(old) == len(new) and len(old) > 15 and old[:15] == new[:15]:
            return "long_digit_suffix_changed"
    return "shortened_prefix" if old.startswith(new) else "changed"


def compare(left, right):
    counts = Counter()
    examples = []

    def flag(kind, before, after, field=None):
        counts[kind] += 1
        if len(examples) < 20:
            examples.append(dict(kind=kind, before=before, after=after, field=field))

    for key, (number, values) in left.items():
        if key not in right:
            flag("missing_key", number, None)
            continue
        other, current = right[key]
        for i, (old, new) in enumerate(zip(values, current, strict=True), 1):
            if old != new:
                flag(pattern(old, new), number, other, i)
    for key, (number, _) in right.items():
        if key not in left:
            flag("added_key", None, number)
    return dict(before_rows=len(left), after_rows=len(right), counts=counts, examples=examples)


def main():
    parser = Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--key", action="append", required=True,
                        help="Stable unique column. Specify exactly once.")
    parser.add_argument("--protect", action="append", required=True)
    parser.add_argument("--max-bytes", type=positive, help="maximum bytes per input")
    parser.add_argument("--max-records", type=positive, help="maximum data records per input")
    args = parser.parse_args()
    if len(args.key) != 1:
        parser.error("exactly one key required")
    fields = [args.key[0], *args.protect]
    if len(set(fields)) != len(fields):
        parser.error("overlapping columns")
    try:
        left = read_table(args.before, fields, "before", args.max_bytes, args.max_records)
        right = read_table(args.after, fields, "after", args.max_bytes, args.max_records)
    except Invalid as exc:
        print(str(exc), file=sys.stderr)
        return 2
    result = compare(left, right)
    print(json.dumps(result, sort_keys=True))
    return int(bool(result["counts"]))


if __name__ == "__main__":
    sys.exit(main())

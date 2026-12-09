"""Blind check of the TR literature map (docs/paper_v2/tr_map/README.md).

sample: draw the 20 papers of the blind check and write blind_sheet.csv with empty code cells.
        The measure cell comes only from sheet_measures.json. If that file lacks a drawn id, or
        a drawn measure, title or sha256 is not non empty text, sample writes no sheet. It never
        overwrites a sheet with a filled cell outside GIVEN.
kappa:  Cohen's kappa per part (P1 to P5) between the filled sheet and Claude's sealed codes.
        Each problem with the sheet or the codes prints one line FAIL <reason>, and the command
        exits 1. A FAIL line never shows a sealed code, because the second coder runs kappa.

The frame leaves out the worked example of the codebook, whose codes the second coder has read.
A part passes at kappa of at least 0.8. Expected agreement of 1 (both coders give one and the
same code to every paper) leaves kappa undefined, and the README counts that as below 0.8.
Standard library only.

Usage: uv run python -m scripts.v2.tr_map sample | kappa [--out PATH]
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import Counter
from itertools import zip_longest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
MAP = ROOT / "docs" / "paper_v2" / "tr_map"
CODES = MAP / "sealed" / "codes_v3.jsonl"
SHEET = MAP / "blind_sheet.csv"
MEASURES = MAP / "sheet_measures.json"  # neutral measure names, so no sheet cell hints at a code
LIBRARY = ROOT / "docs" / "research" / "literature"
WORKED_EXAMPLE = "2608.30362"
SEED = 20261203
SIZE = 20
GATE = 0.8
PARTS = ("P1", "P2", "P3", "P4", "P5")
VALUES = ("yes", "no", "unclear")
FIELDS = ("code", "quote", "line", "note")
GIVEN = ("id", "title", "pdf_sha256", "paper_file", "measure")  # the only cells sample writes
COLUMNS = (list(GIVEN)
           + [f"{p}_{f}" for p in PARTS for f in FIELDS] + ["P4_arm", "other_measure", "notes"])


def load_codes(path: Path) -> dict[str, dict[str, Any]]:
    """Claude's sealed codes by id. A line that is no JSON object with an id raises ValueError,
    and so does an id on two lines."""
    codes: dict[str, dict[str, Any]] = {}
    first_line: dict[str, int] = {}
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if line.strip():
            row = json.loads(line)
            if not isinstance(row, dict) or not isinstance(row.get("id"), str):
                raise ValueError(f"line {number} is not a JSON object with an id")
            pid = row["id"]
            if pid in first_line:
                raise ValueError(f"the id {pid} occurs on lines {first_line[pid]} and {number}")
            codes[pid], first_line[pid] = row, number
    return codes


def draw(ids: list[str] | dict[str, Any]) -> list[str]:
    """The sampled ids, sorted. The frame is every id except the worked example."""
    frame = sorted(i for i in ids if i != WORKED_EXAMPLE)
    return sorted(random.Random(SEED).sample(frame, SIZE))


def kappa(a: list[str], b: list[str]) -> tuple[float, float, float | None]:
    """Observed agreement, expected agreement and Cohen's kappa (None when undefined)."""
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b, strict=True)) / n
    count_a, count_b = Counter(a), Counter(b)
    expected = sum(count_a[v] * count_b[v] for v in VALUES) / (n * n)
    return observed, expected, None if expected == 1 else (observed - expected) / (1 - expected)


def status(value: float | None) -> str:
    if value is None:
        return "undefined"
    return "pass" if value >= GATE else "below"


def sample(codes_path: Path, sheet_path: Path, library: Path, measures_path: Path) -> int:
    if not library.is_dir():
        print(f"tr_map.py: no literature library at {library}", file=sys.stderr)
        return 1
    if sheet_path.exists():
        try:
            with sheet_path.open(newline="", encoding="utf-8-sig") as fh:
                reader = csv.reader(fh)
                header = next(reader, [])
                if any(name not in GIVEN and (cell or "").strip()
                       for row in reader for name, cell in zip_longest(header, row)):
                    print(f"tr_map.py: {sheet_path} has a filled cell outside {', '.join(GIVEN)},"
                          " refusing to overwrite", file=sys.stderr)
                    return 1
        except (OSError, UnicodeDecodeError, csv.Error) as error:  # the sheet may hold codes
            print(f"tr_map.py: cannot read {sheet_path}: {error}, refusing to overwrite",
                  file=sys.stderr)
            return 1
    if not measures_path.is_file():
        print(f"tr_map.py: no measures file at {measures_path}, refusing to write a sheet",
              file=sys.stderr)
        return 1
    try:
        codes = load_codes(codes_path)
        drawn = draw(codes)
    except (OSError, ValueError) as error:
        print(f"tr_map.py: cannot draw the sample from {codes_path}: {error}", file=sys.stderr)
        return 1
    try:
        measures = json.loads(measures_path.read_text(encoding="utf-8"))
        if not isinstance(measures, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as error:
        print(f"tr_map.py: cannot read {measures_path}: {error}, refusing to write a sheet",
              file=sys.stderr)
        return 1
    missing = [pid for pid in drawn if pid not in measures]
    if missing:
        print(f"tr_map.py: {measures_path} lacks the drawn ids {missing}, refusing to write"
              " a sheet", file=sys.stderr)
        return 1
    rows: list[dict[str, Any]] = []
    blank: list[str] = []
    for pid in drawn:
        meta_path = library / pid / "meta.json"
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            if not isinstance(meta, dict):
                raise ValueError("not a JSON object")
        except (OSError, ValueError) as error:
            print(f"tr_map.py: cannot read {meta_path}: {error}, refusing to write a sheet",
                  file=sys.stderr)
            return 1
        given = {"title": meta.get("title"), "pdf_sha256": meta.get("sha256"),
                 "measure": measures[pid]}
        blank += [f"{pid} {name}" for name, value in given.items()
                  if not (isinstance(value, str) and value.strip())]
        rows.append({**dict.fromkeys(COLUMNS, ""), **given, "id": pid,
                     "paper_file": f"docs/research/literature/{pid}/paper.txt"})
    if blank:
        print(f"tr_map.py: no non empty text for {', '.join(blank)}, refusing to write a sheet",
              file=sys.stderr)
        return 1
    try:
        with sheet_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
    except OSError as error:
        print(f"tr_map.py: cannot write {sheet_path}: {error}", file=sys.stderr)
        return 1
    print(f"sampled {len(rows)} of {len(codes) - 1} | seed {SEED} | wrote {sheet_path}")
    return 0


def code_of(value: object) -> str | None:
    """value as one of VALUES after strip and lower, or None when it is not one of them."""
    code = value.strip().lower() if isinstance(value, str) else None
    return code if code in VALUES else None


def sealed_codes(codes: dict[str, dict[str, Any]], drawn: list[str]
                 ) -> tuple[dict[str, list[str]], list[str]]:
    """Claude's codes of each part in drawn order, and one problem per code not in VALUES.
    A problem names the id and the part, never the code."""
    table: dict[str, list[str]] = {part: [] for part in PARTS}
    problems: list[str] = []
    for pid in drawn:
        parts = codes[pid].get("parts")
        for part in PARTS:
            entry = parts.get(part) if isinstance(parts, dict) else None
            code = code_of(entry.get("code") if isinstance(entry, dict) else None)
            if code is None:
                problems.append(f"the sealed code of {pid} {part} is not one of"
                                f" {', '.join(VALUES)}")
            else:
                table[part].append(code)
    return table, problems


def sheet_codes(path: Path, drawn: list[str]) -> tuple[dict[str, list[str]], list[str]]:
    """The second coder's codes of each part in drawn order, and the problems that stop the check.
    Row numbers count the header as row 1, as a spreadsheet shows them."""
    try:
        with path.open(newline="", encoding="utf-8-sig") as fh:  # Excel "CSV UTF-8" adds a BOM
            table = list(csv.reader(fh))
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        return {}, [f"cannot read the sheet {path}: {error}"]
    header, rows = (table[0], table[1:]) if table else ([], [])
    lacking = [name for name in ("id", *(f"{part}_code" for part in PARTS)) if name not in header]
    if lacking:  # a sheet separated by ";" reads as one column
        return {}, [f"the sheet header lacks the columns {', '.join(lacking)}"]
    # An empty name is a column that a spreadsheet export adds, and kappa never reads it.
    repeated = [name for name, count in Counter(header).items() if name and count > 1]
    if repeated:  # the dict of a row would keep the last column of a name
        return {}, [f"the sheet header repeats the columns {', '.join(map(repr, repeated))}"]
    sheet: dict[str, dict[str, str]] = {}
    first_row: dict[str, int] = {}
    problems: list[str] = []
    for number, cells in enumerate(rows, start=2):
        if not cells:
            continue  # a blank line, which csv.DictReader skips as well
        if len(cells) != len(header):
            problems.append(f"row {number} has {len(cells)} cells, the header has {len(header)}")
            continue
        row = dict(zip(header, cells, strict=True))
        pid = row["id"]
        if pid in sheet:
            problems.append(f"the id {pid} occurs on rows {first_row[pid]} and {number}")
            continue
        sheet[pid] = row
        first_row[pid] = number
    if problems:  # the checks below would only repeat these problems
        return {}, problems
    missing, extra = sorted(set(drawn) - set(sheet)), sorted(set(sheet) - set(drawn))
    if missing or extra:
        problems.append(f"the sheet ids differ from the drawn sample: missing {missing},"
                        f" extra {extra}")
    codes: dict[str, list[str]] = {part: [] for part in PARTS}
    for pid in drawn:
        if pid not in sheet:
            continue  # the problem about the ids names it
        for part in PARTS:
            value = sheet[pid][f"{part}_code"]
            code = code_of(value)
            if code is None:
                problems.append(f"{pid} {part}: code {value.strip().lower()!r} is not one of"
                                f" {', '.join(VALUES)}")
            else:
                codes[part].append(code)
    return codes, problems


def agreement(codes_path: Path, sheet_path: Path, out: Path | None) -> int:
    # ValueError: not UTF-8, not JSON, no id, an id twice, too few ids
    try:
        codes = load_codes(codes_path)
        drawn = draw(codes)
    except (OSError, ValueError) as error:
        print(f"FAIL cannot draw the sample from {codes_path}: {error}")
        return 1
    claude, sealed_problems = sealed_codes(codes, drawn)
    coder, sheet_problems = sheet_codes(sheet_path, drawn)
    if sheet_problems or sealed_problems:
        for line in sheet_problems + sealed_problems:
            print(f"FAIL {line}")
        return 1
    lines = ["| part | n | observed | expected | kappa | status | Claude yes/no/unclear |"
             " second coder yes/no/unclear |", "|---|---|---|---|---|---|---|---|"]
    tally: Counter[str] = Counter()
    for part in PARTS:
        a, b = claude[part], coder[part]
        observed, expected, value = kappa(a, b)
        tally[status(value)] += 1
        shown = "undefined" if value is None else f"{value:.3f}"
        counts = ["/".join(str(Counter(x)[v]) for v in VALUES) for x in (a, b)]
        lines.append(f"| {part} | {len(drawn)} | {observed:.3f} | {expected:.3f} | {shown} |"
                     f" {status(value)} | {counts[0]} | {counts[1]} |")
    lines.append(f"KAPPA SUMMARY: {tally['pass']} pass, {tally['below']} below,"
                 f" {tally['undefined']} undefined")
    print("\n".join(lines))
    if out is not None:
        try:
            out.write_text("\n".join(lines) + "\n", encoding="utf-8")
        except OSError as error:
            print(f"FAIL cannot write {out}: {error}")
            return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="blind check of the TR literature map")
    parser.add_argument("command", choices=("sample", "kappa"))
    parser.add_argument("--codes", type=Path, default=CODES)
    parser.add_argument("--sheet", type=Path, default=SHEET)
    parser.add_argument("--library", type=Path, default=LIBRARY)
    parser.add_argument("--measures", type=Path, default=MEASURES)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    if args.command == "sample":
        return sample(args.codes, args.sheet, args.library, args.measures)
    return agreement(args.codes, args.sheet, args.out)


if __name__ == "__main__":
    sys.exit(main())

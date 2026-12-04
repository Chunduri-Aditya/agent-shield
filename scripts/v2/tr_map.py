"""Blind check of the TR literature map (docs/paper_v2/tr_map/README.md).

sample: draw the 20 papers of the blind check and write blind_sheet.csv with empty code cells.
        The measure cell comes only from sheet_measures.json. If that file lacks a drawn id,
        sample writes no sheet. It never overwrites a sheet with a filled cell outside GIVEN.
kappa:  Cohen's kappa per part (P1 to P5) between the filled sheet and Claude's sealed codes.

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
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
            if line.strip()]
    return {row["id"]: row for row in rows}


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
        with sheet_path.open(newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = next(reader, [])
            if any(name not in GIVEN and (cell or "").strip()
                   for row in reader for name, cell in zip_longest(header, row)):
                print(f"tr_map.py: {sheet_path} has a filled cell outside {', '.join(GIVEN)},"
                      " refusing to overwrite", file=sys.stderr)
                return 1
    if not measures_path.is_file():
        print(f"tr_map.py: no measures file at {measures_path}, refusing to write a sheet",
              file=sys.stderr)
        return 1
    codes = load_codes(codes_path)
    measures = json.loads(measures_path.read_text(encoding="utf-8"))
    drawn = draw(codes)
    missing = [pid for pid in drawn if pid not in measures]
    if missing:
        print(f"tr_map.py: {measures_path} lacks the drawn ids {missing}, refusing to write"
              " a sheet", file=sys.stderr)
        return 1
    rows = []
    for pid in drawn:
        meta = json.loads((library / pid / "meta.json").read_text(encoding="utf-8"))
        row = dict.fromkeys(COLUMNS, "")
        row.update(id=pid, title=meta["title"], pdf_sha256=meta.get("sha256", ""),
                   paper_file=f"docs/research/literature/{pid}/paper.txt", measure=measures[pid])
        rows.append(row)
    with sheet_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"sampled {len(rows)} of {len(codes) - 1} | seed {SEED} | wrote {sheet_path}")
    return 0


def agreement(codes_path: Path, sheet_path: Path, out: Path | None) -> int:
    codes = load_codes(codes_path)
    with sheet_path.open(newline="", encoding="utf-8") as fh:
        sheet = {row["id"]: row for row in csv.DictReader(fh)}
    drawn = draw(codes)
    missing, extra = sorted(set(drawn) - set(sheet)), sorted(set(sheet) - set(drawn))
    problems = [f"the sheet ids differ from the drawn sample: missing {missing}, extra {extra}"
                ] if missing or extra else []
    for pid in sorted(set(sheet) & set(drawn)):
        for part in PARTS:
            value = sheet[pid].get(f"{part}_code", "").strip().lower()
            if value not in VALUES:
                problems.append(f"{pid} {part}: code {value!r} is not one of {', '.join(VALUES)}")
    if problems:
        for line in problems:
            print(f"FAIL {line}")
        return 1
    lines = ["| part | n | observed | expected | kappa | status | Claude yes/no/unclear |"
             " second coder yes/no/unclear |", "|---|---|---|---|---|---|---|---|"]
    tally: Counter[str] = Counter()
    for part in PARTS:
        a = [codes[pid]["parts"][part]["code"] for pid in drawn]
        b = [sheet[pid][f"{part}_code"].strip().lower() for pid in drawn]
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
        out.write_text("\n".join(lines) + "\n", encoding="utf-8")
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

"""Check every row of the v1.2 citation record against the texts it cites.

`docs/paper_v2/V1_2_CITATION_CORRECTIONS.md` feeds the citation table of the v1.2
"Corrections from v1.1" section. Each table row names a v1.1 text, the line that holds it in
the published source (`base line`, a line of `git show 0fa6e62:paper_v1.1.tex`) and in the
research copy (`copy line`, a line of `research/paper/paper_v1.1.tex`), and a short quote from
the cited paper with the line where it begins in its pdftotext extract
(`docs/research/literature/<arXiv id>/paper.txt`). Three checks per row:

* base: the v1.1 text is in its base line. Skipped when the base commit is not in the clone.
* copy: the v1.1 text is in its copy line.
  `none` in the base line or copy line column means that file does not hold the v1.1 text, so
  that check does not run for the row. A row with `none` in both fails, as it would check no
  v1.1 text.
* source: the quote begins inside its source line and may run on into the lines after it. A
  quote that begins on any other line fails. The library is local only, so this check is
  skipped when the library folder is missing; a missing paper in a library that exists is a
  failure. The quote limit of 60 characters holds on every row, library or not.

Lines count from 1, and every file is split on "\\n" only. Text is compared after collapsing
whitespace, so a quote may cross a wrapped line. A row that does not parse, a repeated id and
a record with no row are failures too. Each failure prints one line before the summary line,
and any failure exits 1. `--strict` also fails every skipped check. Standard library only, no
network.

Usage: `uv run python -m scripts.v2.check_citation_record [--strict]`
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECORD = ROOT / "docs" / "paper_v2" / "V1_2_CITATION_CORRECTIONS.md"
COPY = ROOT / "research" / "paper" / "paper_v1.1.tex"
LIBRARY = ROOT / "docs" / "research" / "literature"
BASE_REF = "0fa6e62"  # the published v1.1 (D59)
BASE_PATH = "paper_v1.1.tex"
COLUMNS = ("id", "kind", "base line", "copy line", "v1.1 text", "corrected text", "source",
           "source line", "source quote")
MAX_QUOTE = 60
GIT_TIMEOUT = 30
_LINE = re.compile(r"[1-9][0-9]*")
_ARXIV_ID = re.compile(r"[0-9]{4}\.[0-9]{4,5}")
_SEPARATOR = re.compile(r":?-+:?")
_GIT_REF = re.compile(r"[0-9A-Za-z][0-9A-Za-z._/-]*")


@dataclass(frozen=True)
class Row:
    """The checked cells of one record row; `at` is the row's line in the record."""

    id: str
    at: int
    base_line: int | None
    copy_line: int | None
    text: str
    source: str
    source_line: int
    quote: str


def flat(text: str) -> str:
    """Collapse every run of whitespace, form feeds included, to one space."""
    return " ".join(text.split())


def file_lines(text: str) -> list[str]:
    """Split on "\\n" only. str.splitlines() also splits on the form feeds that pdftotext
    writes at page breaks, which would shift every later line number."""
    return text.removesuffix("\n").split("\n")


def split_cells(line: str) -> list[str]:
    """The cells of one table line. A bar inside backticks belongs to its cell."""
    cells, cell, code = [], "", False
    for ch in line.strip():
        if ch == "`":
            code = not code
        if ch == "|" and not code:
            cells.append(cell.strip())
            cell = ""
        else:
            cell += ch
    cells.append(cell.strip())
    # The leading bar leaves an empty first cell, and the trailing bar an empty last one.
    return cells[1:-1] if cells[-1] == "" else cells[1:]


def _line_number(cell: str, column: str) -> int:
    if not _LINE.fullmatch(cell):
        raise ValueError(f"{column} {cell!r} is not a line number")
    return int(cell)


def _code(cell: str, column: str) -> str:
    # An empty text is in every line, so it would pass its check without checking anything.
    if len(cell) < 2 or cell[0] != "`" or cell[-1] != "`" or not flat(cell[1:-1]):
        raise ValueError(f"{column} {cell!r} is empty or not in backticks")
    return cell[1:-1]


def _row(cells: list[str], at: int) -> Row:
    cell = dict(zip(COLUMNS, cells, strict=True))
    if not cell["id"]:
        raise ValueError("the id is empty")
    if not _ARXIV_ID.fullmatch(cell["source"]):
        raise ValueError(f"source {cell['source']!r} is not an arXiv id")
    base_line, copy_line = (None if cell[c] == "none" else _line_number(cell[c], c)
                            for c in ("base line", "copy line"))
    if base_line is None and copy_line is None:
        raise ValueError("base line and copy line are both none, so the row checks no v1.1"
                         " text")
    return Row(id=cell["id"], at=at, base_line=base_line, copy_line=copy_line,
               text=_code(cell["v1.1 text"], "v1.1 text"), source=cell["source"],
               source_line=_line_number(cell["source line"], "source line"),
               quote=_code(cell["source quote"], "source quote"))


def parse_record(text: str) -> tuple[list[Row], list[str]]:
    """Every row of every table in the record, and one failure line per row that does not
    parse or repeats an id. A table must open with the COLUMNS header."""
    rows: list[Row] = []
    failures: list[str] = []
    first_at: dict[str, int] = {}
    table = "out"  # "out" of a table, in its "rows", or "skip" a table with a wrong header
    for at, line in enumerate(file_lines(text), 1):
        if not line.lstrip().startswith("|"):
            table = "out"
            continue
        cells = split_cells(line)
        if table == "out":
            table = "rows" if tuple(cells) == COLUMNS else "skip"
            if table == "skip":
                failures.append(f"FAIL record line {at}: the table header is not"
                                f" | {' | '.join(COLUMNS)} |")
            continue
        if table == "skip" or all(_SEPARATOR.fullmatch(c) for c in cells):
            continue
        if len(cells) != len(COLUMNS):
            failures.append(f"FAIL record line {at}: {len(cells)} cells, expected"
                            f" {len(COLUMNS)}")
            continue
        try:
            row = _row(cells, at)
        except ValueError as exc:
            failures.append(f"FAIL record line {at}: {exc}")
            continue
        if row.id in first_at:
            failures.append(f"FAIL {row.id} record line {at}: the id repeats (first at record"
                            f" line {first_at[row.id]})")
        first_at.setdefault(row.id, at)
        rows.append(row)
    return rows, failures


def read_base(ref: str) -> list[str] | None:
    """The lines of the published source at `ref`, or None when the commit is not in this
    clone (a shallow checkout)."""
    # Only PATH and HOME reach git; HOME holds the safe.directory setting that CI needs.
    env = {"PATH": os.environ.get("PATH", os.defpath)}
    if "HOME" in os.environ:
        env["HOME"] = os.environ["HOME"]
    present = subprocess.run(["git", "cat-file", "-e", f"{ref}^{{commit}}"], cwd=ROOT,
                             env=env, capture_output=True, timeout=GIT_TIMEOUT, check=False)
    if present.returncode != 0:
        return None
    shown = subprocess.run(["git", "show", f"{ref}:{BASE_PATH}"], cwd=ROOT, env=env,
                           capture_output=True, timeout=GIT_TIMEOUT, check=True)
    return file_lines(shown.stdout.decode("utf-8"))


def _not_in_line(lines: list[str], n: int, text: str) -> str | None:
    """Why `text` is not inside line `n`, or None when it is."""
    return None if flat(text) in flat("\n".join(lines[n - 1:n])) else f"{text!r} not found"


def _not_begun_in_line(lines: list[str], n: int, quote: str) -> str | None:
    """Why `quote` does not begin inside line `n`, or None when it does. The quote may run on
    into the lines after line `n`."""
    line = flat("\n".join(lines[n - 1:n]))
    # Flattened, the text from line n on opens with line n itself, so the first match of the
    # quote begins inside line n exactly when it starts before the end of that line.
    start = flat("\n".join(lines[n - 1:])).find(flat(quote))
    return None if 0 <= start < len(line) else f"{quote!r} does not begin in this line"


def check_rows(rows: list[Row], base: list[str] | None, copy: list[str], library: Path, *,
               strict: bool) -> tuple[list[str], Counter[str]]:
    """Run the base, copy and source checks; return the failure lines and the check counts.
    `base` is None when the base commit is not in the clone."""
    failures: list[str] = []
    counts: Counter[str] = Counter()
    have_library = library.is_dir()

    def fail(row: Row, check: str, n: int, reason: str | None) -> None:
        if reason:
            failures.append(f"FAIL {row.id} {check} line {n}: {reason}")

    for row in rows:
        if row.base_line is not None:
            if base is None:
                counts["base skipped"] += 1
                if strict:
                    fail(row, "base", row.base_line,
                         "skipped, the base commit is not in this clone")
            else:
                counts["base"] += 1
                fail(row, "base", row.base_line, _not_in_line(base, row.base_line, row.text))
        if row.copy_line is not None:
            counts["copy"] += 1
            fail(row, "copy", row.copy_line, _not_in_line(copy, row.copy_line, row.text))
        if len(row.quote) > MAX_QUOTE:
            fail(row, "source", row.source_line,
                 f"the quote has {len(row.quote)} characters, the limit is {MAX_QUOTE}")
        if not have_library:
            counts["source skipped"] += 1
            if strict:
                fail(row, "source", row.source_line, f"skipped, no library at {library}")
            continue
        counts["source"] += 1
        paper = library / row.source / "paper.txt"
        if not paper.is_file():
            fail(row, "source", row.source_line, f"{paper} is missing")
            continue
        lines = file_lines(paper.read_text(encoding="utf-8"))
        fail(row, "source", row.source_line,
             _not_begun_in_line(lines, row.source_line, row.quote))
    return failures, counts


def _git_ref(value: str) -> str:
    # The ref goes into a git argument list, so a leading dash would read as an option.
    if not _GIT_REF.fullmatch(value):
        raise argparse.ArgumentTypeError(f"{value!r} is not a commit or branch name")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="check every row of the v1.2 citation record against the texts it cites")
    parser.add_argument("--record", type=Path, default=RECORD, help="the record to check")
    base = parser.add_mutually_exclusive_group()
    base.add_argument("--base-ref", type=_git_ref, default=BASE_REF,
                      help=f"the commit that holds the published {BASE_PATH}")
    base.add_argument("--base-file", type=Path,
                      help="read the published source from this file instead of git")
    parser.add_argument("--copy", type=Path, default=COPY, help="the research copy")
    parser.add_argument("--library", type=Path, default=LIBRARY,
                        help="the literature library, one <arXiv id>/paper.txt per paper")
    parser.add_argument("--strict", action="store_true", help="fail every skipped check too")
    args = parser.parse_args(argv)
    try:
        rows, failures = parse_record(args.record.read_text(encoding="utf-8"))
        base_lines = (file_lines(args.base_file.read_text(encoding="utf-8")) if args.base_file
                      else read_base(args.base_ref))
        copy = file_lines(args.copy.read_text(encoding="utf-8"))
        checked, counts = check_rows(rows, base_lines, copy, args.library, strict=args.strict)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"check_citation_record.py: {exc}", file=sys.stderr)
        return 1
    if not rows:
        failures.append("FAIL record: no row parses")
    failures += checked
    for line in failures:
        print(line)
    print(f"rows {len(rows)} | base checked {counts['base']} skipped {counts['base skipped']}"
          f" | copy checked {counts['copy']} | source checked {counts['source']}"
          f" skipped {counts['source skipped']} | failures {len(failures)}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
